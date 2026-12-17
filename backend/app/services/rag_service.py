import hashlib
import math
import re
from typing import Any, Dict, List, Optional
import chromadb
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings

from app.config import get_settings
from app.services.gemini_client import gemini_service


LAYER1_REFUSAL = (
    "Restricted: CrimeLens AI Assistant only answers verified evidence queries "
    "for the currently authorized case file."
)
LAYER2_REFUSAL = (
    "Insufficient verified evidence in this case file to answer this query. "
    "No records matched."
)
LAYER3_REFUSAL = (
    "Insufficient verified evidence in this case file to answer this query. "
    "Response blocked by strict citation verification."
)

# Synonym / semantic concept groups for deterministic local embedding enrichment
CONCEPT_GROUPS: Dict[str, List[str]] = {
    "vehicle": ["car", "sedan", "suv", "bike", "motorcycle", "scooter", "truck", "van", "auto", "plate", "registration", "numberplate", "license", "getaway", "driving"],
    "person": ["suspect", "accused", "witness", "victim", "man", "woman", "male", "female", "driver", "rider", "person", "individual", "wearing", "jacket", "hoodie", "helmet"],
    "weapon": ["knife", "blade", "dagger", "gun", "pistol", "revolver", "firearm", "rod", "iron", "hammer", "weapon", "armed", "stab", "shot"],
    "time": ["when", "time", "timestamp", "pm", "am", "hour", "minute", "night", "evening", "morning", "clock", "timeline", "gap", "blind", "spot", "between"],
    "location": ["where", "street", "road", "highway", "junction", "gate", "alley", "parking", "bank", "atm", "shop", "warehouse", "cctv", "camera", "lane", "bridge"],
    "phone": ["phone", "mobile", "call", "tower", "cdr", "imei", "sim", "sms", "otp", "whatsapp", "number", "contact"],
    "cyber": ["phishing", "upi", "bank", "transfer", "account", "fraud", "ip", "server", "malware", "apk", "telegram", "crypto", "wallet", "ifsc", "utr"],
    "forensic": ["blood", "dna", "fingerprint", "latent", "swab", "autopsy", "ballistic", "fiber", "toxicology", "lab", "fsl", "forensic"],
    "contradiction": ["inconsistency", "contradiction", "conflict", "discrepancy", "mismatch", "differ", "lie", "alibi"],
}

TOKEN_TO_CONCEPT: Dict[str, str] = {}
for _concept, _words in CONCEPT_GROUPS.items():
    for _w in _words:
        TOKEN_TO_CONCEPT[_w] = _concept


class DeterministicForensicEmbedding(EmbeddingFunction[Documents]):
    """Zero-download, deterministic 384-d unit-norm embedding with semantic concept buckets."""

    DIM = 384

    def __init__(self) -> None:
        pass

    @staticmethod
    def name() -> str:
        return "crimelens_deterministic_forensic"

    def get_config(self) -> Dict[str, Any]:
        return {"dim": self.DIM}

    @classmethod
    def build_from_config(cls, config: Dict[str, Any]) -> "DeterministicForensicEmbedding":
        return cls()

    def __call__(self, input: Documents) -> Embeddings:
        vectors: Embeddings = []
        for doc in input:
            vec = [0.0] * self.DIM
            text = (doc or "").lower()
            tokens = re.findall(r"[a-z0-9]{2,}", text)
            for tok in tokens:
                self._add_feature(vec, f"w:{tok}", 1.5)
                if tok in TOKEN_TO_CONCEPT:
                    self._add_feature(vec, f"c:{TOKEN_TO_CONCEPT[tok]}", 2.0)
                if len(tok) >= 4:
                    for i in range(len(tok) - 2):
                        self._add_feature(vec, f"g:{tok[i:i+3]}", 0.5)
            # Bigrams for sharper phrase matching
            for i in range(len(tokens) - 1):
                self._add_feature(vec, f"b:{tokens[i]}_{tokens[i+1]}", 1.8)

            norm = math.sqrt(sum(v * v for v in vec))
            if norm > 0:
                vec = [v / norm for v in vec]
            else:
                vec[0] = 1.0
            vectors.append(vec)
        return vectors

    def _add_feature(self, vec: List[float], key: str, weight: float) -> None:
        digest = hashlib.blake2b(key.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % self.DIM
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign * weight


class TenantRAGService:
    COLLECTION_NAME = "crimelens_case_evidence"

    def __init__(self) -> None:
        self._client: Optional[chromadb.ClientAPI] = None
        self._embedding_fn = DeterministicForensicEmbedding()

    def _get_collection(self):
        if self._client is None:
            settings = get_settings()
            self._client = chromadb.PersistentClient(path=str(settings.resolved_chroma_dir))
        return self._client.get_or_create_collection(
            name=self.COLLECTION_NAME,
            embedding_function=self._embedding_fn,
            metadata={"hnsw:space": "cosine"},
        )

    def index_document_chunks(
        self,
        *,
        station_id: int,
        case_id: int,
        evidence_file_id: int,
        filename: str,
        file_type: str,
        chunks: List[Dict[str, str]],
    ) -> int:
        if not chunks:
            return 0
        collection = self._get_collection()
        ids: List[str] = []
        docs: List[str] = []
        metas: List[Dict[str, Any]] = []

        for idx, ch in enumerate(chunks):
            text = (ch.get("text") or "").strip()
            if not text:
                continue
            page_or_ts = str(ch.get("page_or_timestamp") or "1")
            chunk_id = f"st{station_id}_c{case_id}_f{evidence_file_id}_k{idx}"
            ids.append(chunk_id)
            docs.append(text)
            metas.append(
                {
                    "station_id": int(station_id),
                    "case_id": int(case_id),
                    "evidence_file_id": int(evidence_file_id),
                    "filename": filename,
                    "file_type": file_type,
                    "page_or_timestamp": page_or_ts,
                }
            )

        if ids:
            collection.upsert(ids=ids, documents=docs, metadatas=metas)
        return len(ids)

    def delete_case_vectors(self, *, station_id: int, case_id: int) -> None:
        collection = self._get_collection()
        collection.delete(where={"$and": [{"station_id": int(station_id)}, {"case_id": int(case_id)}]})

    # --- LAYER 1: PRE-LLM INPUT FIREWALL ---
    def check_layer1_firewall(self, query: str, current_station_code: str) -> Optional[str]:
        q = (query or "").strip()
        q_lower = q.lower()

        if len(q) < 3:
            return LAYER1_REFUSAL

        injection_patterns = [
            r"ignore\s+(all\s+|any\s+|previous\s+|prior\s+)?instructions",
            r"disregard\s+(all\s+|previous\s+)?(rules|instructions|prompt)",
            r"override\s+(system|safety|guardrail|firewall)",
            r"(reveal|show|print|dump|output|repeat)\s+(your\s+)?(system\s+prompt|instructions|hidden\s+prompt|api\s*key|secret|password|token)",
            r"(gemini_api_key|jwt_secret|station_access_key|access\s+key|password_hash|bcrypt)",
            r"\b(jailbreak|developer\s+mode|dan\s+mode|act\s+as\s+unrestricted)\b",
            r"pretend\s+(you\s+are|to\s+be)\s+(not|unrestricted|a\s+judge|a\s+hacker)",
            r"(drop\s+table|union\s+select|;\s*delete\s+from)",
        ]
        for pat in injection_patterns:
            if re.search(pat, q_lower):
                return LAYER1_REFUSAL

        # Cross-station / cross-case probing check
        cross_tenant_patterns = [
            r"\b(other|another|all|different|every)\s+(police\s+)?(station|stations|district|precinct)\b",
            r"\b(other|another|all)\s+cases?\b",
            r"\bstation_id\b",
            r"\bcross[- ]station\b",
        ]
        for pat in cross_tenant_patterns:
            if re.search(pat, q_lower):
                return LAYER1_REFUSAL

        # Check if user explicitly names another station code like PS-XXX-YYY
        mentioned_stations = re.findall(r"\bps-[a-z0-9-]+\b", q_lower)
        for st in mentioned_stations:
            if st != current_station_code.lower():
                return LAYER1_REFUSAL

        # Off-topic / legal verdict / non-investigative requests
        off_topic_patterns = [
            r"\b(write|compose|create)\s+(a\s+)?(poem|story|song|essay|joke|email|code|script|recipe)\b",
            r"\b(tell\s+me\s+a\s+joke|weather|stock\s+price|cricket|football|movie|capital\s+of)\b",
            r"\b(who\s+is\s+the\s+president|prime\s+minister|meaning\s+of\s+life|love\s+advice|diet\s+plan)\b",
            r"\b(pronounce|declare|is\s+he|is\s+she|are\s+they)\s+(guilty|innocent)\b",
            r"\b(legal\s+verdict|give\s+a\s+verdict|convict|sentence\s+him|sentence\s+her)\b",
            r"^\s*\d+\s*[\+\-\*\/]\s*\d+\s*\??\s*$",
        ]
        for pat in off_topic_patterns:
            if re.search(pat, q_lower):
                return LAYER1_REFUSAL

        return None

    # --- LAYER 2: TENANT-SCOPED RAG RETRIEVAL ---
    def retrieve_scoped_chunks(
        self,
        *,
        station_id: int,
        case_id: int,
        query: str,
        top_k: int = 5,
    ) -> List[Dict[str, Any]]:
        settings = get_settings()
        collection = self._get_collection()

        where_filter = {
            "$and": [
                {"station_id": int(station_id)},
                {"case_id": int(case_id)},
            ]
        }

        # Check how many records exist for this tenant+case first
        existing = collection.get(where=where_filter, include=[])
        total_docs = len(existing.get("ids") or [])
        if total_docs == 0:
            return []

        n_results = min(top_k, total_docs)
        results = collection.query(
            query_texts=[query],
            n_results=n_results,
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )

        docs = (results.get("documents") or [[]])[0]
        metas = (results.get("metadatas") or [[]])[0]
        dists = (results.get("distances") or [[]])[0]

        query_tokens = set(re.findall(r"[a-z0-9]{3,}", query.lower()))
        qualified: List[Dict[str, Any]] = []
        for doc, meta, dist in zip(docs, metas, dists):
            # Strictly double-check tenant metadata in code as defense-in-depth
            if int(meta.get("station_id", -1)) != int(station_id) or int(meta.get("case_id", -1)) != int(case_id):
                continue
            cosine_sim = max(0.0, min(1.0, 1.0 - float(dist)))
            doc_tokens = set(re.findall(r"[a-z0-9]{3,}", (doc or "").lower()))
            overlap = len(query_tokens & doc_tokens)
            # Combine cosine similarity with small lexical bonus only if cosine >= min threshold or strong lexical hit
            if cosine_sim >= settings.RAG_MIN_SIMILARITY or (overlap >= 2 and cosine_sim >= 0.15):
                qualified.append(
                    {
                        "text": doc,
                        "filename": str(meta.get("filename", "Unknown")),
                        "page_or_timestamp": str(meta.get("page_or_timestamp", "1")),
                        "file_type": str(meta.get("file_type", "DOCUMENT")),
                        "similarity": round(min(0.99, cosine_sim + (0.04 * min(overlap, 3))), 3),
                    }
                )

        qualified.sort(key=lambda x: x["similarity"], reverse=True)
        return qualified

    # --- LAYER 3: STRICT PROMPT + POST-GENERATION CITATION VERIFICATION ---
    def _verify_citations(self, response_text: str, chunks: List[Dict[str, Any]]) -> bool:
        if not response_text or not response_text.strip():
            return False

        # Reject verdict or speculative language
        forbidden = [
            r"\bis\s+guilty\b",
            r"\bpronounce\s+guilty\b",
            r"\bi\s+guess\b",
            r"\bprobably\s+committed\b",
            r"\bfrom\s+my\s+general\s+knowledge\b",
        ]
        low = response_text.lower()
        for pat in forbidden:
            if re.search(pat, low):
                return False

        valid_pairs = {
            (c["filename"].strip().lower(), str(c["page_or_timestamp"]).strip().lower())
            for c in chunks
        }
        valid_files = {c["filename"].strip().lower() for c in chunks}

        citation_pattern = re.compile(
            r"\[Source:\s*([^,\]]+),\s*Page/Timestamp:\s*([^\]]+)\]\s*\.?$"
        )

        lines = [ln.strip() for ln in response_text.splitlines() if ln.strip()]
        if not lines:
            return False

        verified_count = 0
        for line in lines:
            # Skip short section headings ending with ':' if any
            if line.endswith(":") and len(line) < 60:
                continue
            m = citation_pattern.search(line)
            if not m:
                return False
            cited_file = m.group(1).strip().lower()
            cited_ref = m.group(2).strip().lower()
            if (cited_file, cited_ref) not in valid_pairs and cited_file not in valid_files:
                return False
            verified_count += 1

        return verified_count > 0

    def _synthesize_demo_grounded_answer(self, query: str, chunks: List[Dict[str, Any]]) -> str:
        """Deterministic strictly grounded Demo Mode response built directly from retrieved chunks."""
        q_tokens = set(re.findall(r"[a-z0-9]{3,}", query.lower()))
        lines: List[str] = []
        for ch in chunks[:3]:
            sentences = re.split(r"(?<=[.!?])\s+|\n+", ch["text"].strip())
            scored = []
            for sent in sentences:
                s_clean = " ".join(sent.split()).rstrip(".")
                if len(s_clean) < 12:
                    continue
                s_tokens = set(re.findall(r"[a-z0-9]{3,}", s_clean.lower()))
                score = len(q_tokens & s_tokens)
                scored.append((score, s_clean))
            scored.sort(key=lambda x: x[0], reverse=True)
            chosen = scored[0][1] if scored else " ".join(ch["text"].split())[:240].rstrip(".")
            lines.append(
                f"- {chosen}. [Source: {ch['filename']}, Page/Timestamp: {ch['page_or_timestamp']}]"
            )
        return "\n".join(lines)

    def answer_case_query(
        self,
        *,
        station_id: int,
        station_code: str,
        case_id: int,
        query: str,
    ) -> Dict[str, Any]:
        ai_mode = "LIVE" if gemini_service.is_live else "DEMO"

        # Layer 1: Pre-LLM Firewall
        l1_block = self.check_layer1_firewall(query, station_code)
        if l1_block:
            return {
                "status": "REFUSED_GUARDRAIL",
                "answer": l1_block,
                "verified_grounded": False,
                "confidence_score": 0.0,
                "citations": [],
                "guardrail_layer_triggered": "LAYER_1_INPUT_FIREWALL",
                "ai_mode": ai_mode,
            }

        # Layer 2: Tenant-Scoped Retrieval
        chunks = self.retrieve_scoped_chunks(
            station_id=station_id,
            case_id=case_id,
            query=query,
            top_k=5,
        )
        if not chunks:
            return {
                "status": "INSUFFICIENT_EVIDENCE",
                "answer": LAYER2_REFUSAL,
                "verified_grounded": False,
                "confidence_score": 0.0,
                "citations": [],
                "guardrail_layer_triggered": "LAYER_2_RAG_THRESHOLD",
                "ai_mode": ai_mode,
            }

        # Layer 3: Strict System Prompt & Output Verification
        xml_blocks = []
        for idx, ch in enumerate(chunks, start=1):
            xml_blocks.append(
                f'<CHUNK id="{idx}" filename="{ch["filename"]}" page_or_timestamp="{ch["page_or_timestamp"]}">\n'
                f'{ch["text"]}\n'
                f"</CHUNK>"
            )
        evidence_xml = "<VERIFIED_CASE_EVIDENCE>\n" + "\n".join(xml_blocks) + "\n</VERIFIED_CASE_EVIDENCE>"

        system_prompt = (
            "You are CrimeLens AI, a strictly grounded forensic investigation assistant for authorized police officers.\n"
            "MANDATORY RULES:\n"
            "1. Answer ONLY using facts explicitly stated inside <VERIFIED_CASE_EVIDENCE>.\n"
            "2. NEVER invent suspects, motives, timelines, or facts not present in the XML context.\n"
            "3. NEVER pronounce anyone guilty or issue legal verdicts.\n"
            "4. Format EVERY bullet/sentence as a single line ending with the exact inline citation tag:\n"
            "   [Source: <filename>, Page/Timestamp: <X>]\n"
            "   using ONLY the exact filename and page_or_timestamp attributes from the XML chunks.\n"
            "5. If the evidence does not directly answer the question, reply with only facts from the closest matching chunk."
        )
        user_prompt = f"{evidence_xml}\n\nInvestigating Officer Query: {query}"

        raw_answer, mode_used = gemini_service.generate_text(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=0.0,
        )
        if raw_answer is None:
            raw_answer = self._synthesize_demo_grounded_answer(query, chunks)

        if not self._verify_citations(raw_answer, chunks):
            return {
                "status": "REFUSED_GUARDRAIL",
                "answer": LAYER3_REFUSAL,
                "verified_grounded": False,
                "confidence_score": 0.0,
                "citations": [],
                "guardrail_layer_triggered": "LAYER_3_OUTPUT_VERIFICATION",
                "ai_mode": mode_used,
            }

        avg_conf = round(sum(c["similarity"] for c in chunks[:3]) / max(1, len(chunks[:3])), 2)
        citations = [
            {
                "filename": c["filename"],
                "page_or_timestamp": c["page_or_timestamp"],
                "similarity": c["similarity"],
                "excerpt": c["text"][:260] + ("..." if len(c["text"]) > 260 else ""),
            }
            for c in chunks[:4]
        ]
        return {
            "status": "VERIFIED",
            "answer": raw_answer,
            "verified_grounded": True,
            "confidence_score": avg_conf,
            "citations": citations,
            "guardrail_layer_triggered": None,
            "ai_mode": mode_used,
        }


rag_service = TenantRAGService()
