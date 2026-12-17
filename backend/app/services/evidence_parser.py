import re
from pathlib import Path
from typing import Any, Dict, List, Tuple
import pymupdf

from app.services.gemini_client import gemini_service


def parse_document_pages(file_path: Path) -> List[Dict[str, str]]:
    """Extract text page-by-page from PDF (PyMuPDF) or plain text/markdown/json files."""
    suffix = file_path.suffix.lower()
    pages: List[Dict[str, str]] = []
    if suffix == ".pdf":
        doc = pymupdf.open(str(file_path))
        try:
            for idx, page in enumerate(doc, start=1):
                txt = (page.get_text("text") or "").strip()
                if txt:
                    pages.append({"page_or_timestamp": f"Page {idx}", "text": txt})
        finally:
            doc.close()
    else:
        raw = file_path.read_text(encoding="utf-8", errors="ignore").strip()
        if raw:
            # Split long text files into ~900-char logical sections for clean RAG retrieval
            paragraphs = [p.strip() for p in re.split(r"\n\s*\n", raw) if p.strip()]
            buf = ""
            sec_idx = 1
            for p in paragraphs:
                if len(buf) + len(p) > 950 and buf:
                    pages.append({"page_or_timestamp": f"Section {sec_idx}", "text": buf.strip()})
                    sec_idx += 1
                    buf = p
                else:
                    buf = f"{buf}\n\n{p}".strip() if buf else p
            if buf:
                pages.append({"page_or_timestamp": f"Section {sec_idx}", "text": buf.strip()})
    return pages


def extract_entities_from_pages(
    pages: List[Dict[str, str]],
    filename: str,
) -> List[Dict[str, str]]:
    """Extract Persons, Vehicles, Locations, Weapons, Phone Numbers, and Dates/Times."""
    full_text = "\n".join(f"[{p['page_or_timestamp']}] {p['text']}" for p in pages)
    if not full_text.strip():
        return []

    if gemini_service.is_live:
        sys_prompt = (
            "Extract forensic entities from the police document. Return a JSON object with key 'entities' "
            "containing a list of items with keys: entity_type (one of PERSON, VEHICLE, LOCATION, WEAPON, "
            "PHONE, DATETIME), value, context_snippet, source_ref (use the bracketed page/section)."
        )
        parsed, _ = gemini_service.generate_json(
            system_prompt=sys_prompt,
            user_prompt=full_text[:12000],
            temperature=0.0,
        )
        if isinstance(parsed, dict) and isinstance(parsed.get("entities"), list):
            cleaned: List[Dict[str, str]] = []
            valid_types = {"PERSON", "VEHICLE", "LOCATION", "WEAPON", "PHONE", "DATETIME"}
            for item in parsed["entities"]:
                etype = str(item.get("entity_type", "")).upper().strip()
                val = str(item.get("value", "")).strip()
                if etype in valid_types and val:
                    cleaned.append(
                        {
                            "entity_type": etype,
                            "value": val[:250],
                            "normalized_value": val.lower()[:250],
                            "context_snippet": str(item.get("context_snippet", ""))[:300],
                            "source_ref": f"{filename} ({item.get('source_ref', 'Page 1')})",
                        }
                    )
            if cleaned:
                return cleaned

    return _deterministic_entity_extraction(pages, filename)


def _deterministic_entity_extraction(
    pages: List[Dict[str, str]],
    filename: str,
) -> List[Dict[str, str]]:
    results: List[Dict[str, str]] = []
    seen: set[Tuple[str, str]] = set()

    def add(etype: str, value: str, snippet: str, ref: str) -> None:
        val = " ".join(value.split()).strip(" .,:;()")
        if len(val) < 2:
            return
        key = (etype, val.lower())
        if key in seen:
            return
        seen.add(key)
        results.append(
            {
                "entity_type": etype,
                "value": val[:250],
                "normalized_value": val.lower()[:250],
                "context_snippet": snippet[:280],
                "source_ref": f"{filename} ({ref})",
            }
        )

    vehicle_plate_re = re.compile(r"\b[A-Z]{2}[-\s]?\d{1,2}[-\s]?[A-Z]{1,3}[-\s]?\d{3,4}\b")
    vehicle_desc_re = re.compile(
        r"\b(?:black|white|silver|grey|gray|red|blue|dark)\s+(?:sedan|suv|hatchback|motorcycle|bike|scooter|van|car|creta|swift|pulsar|innova|scorpio)\b",
        re.IGNORECASE,
    )
    phone_re = re.compile(r"(?:\+91[-\s]?)?\b[6-9]\d{4}[-\s]?\d{5}\b")
    datetime_re = re.compile(
        r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4})?(?:\s*(?:at|around|@)?\s*\d{1,2}:\d{2}(?::\d{2})?\s*(?:AM|PM|hrs|IST)?)\b",
        re.IGNORECASE,
    )
    weapon_re = re.compile(
        r"\b(?:steel\s+rod|iron\s+rod|crowbar|kitchen\s+knife|pocket\s+knife|switchblade|dagger|knife|country[- ]made\s+pistol|pistol|revolver|9mm\s+handgun|firearm|hammer|machete|acid\s+bottle)\b",
        re.IGNORECASE,
    )
    location_re = re.compile(
        r"\b(?:[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,3}\s+(?:Road|Street|Junction|Cross|Circle|Nagar|Colony|Market|Gate|Bridge|Bank|Plaza|Avenue|Lane|Highway|Complex|ATM|Station|Enclave))\b"
    )
    person_label_re = re.compile(
        r"(?:Suspect|Witness|Victim|Complainant|Accused|Officer|Inspector|Constable|Driver|Manager|Guard|Name)\s*[:\-]\s*([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})"
    )
    titled_person_re = re.compile(
        r"\b(?:Mr\.|Ms\.|Mrs\.|Dr\.|SI|CI|Inspector)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})"
    )

    for page in pages:
        ref = page["page_or_timestamp"]
        text = page["text"]
        for line in text.splitlines():
            ln = line.strip()
            if not ln:
                continue
            for m in vehicle_plate_re.finditer(ln):
                add("VEHICLE", m.group(0), ln, ref)
            for m in vehicle_desc_re.finditer(ln):
                add("VEHICLE", m.group(0), ln, ref)
            for m in phone_re.finditer(ln):
                add("PHONE", m.group(0), ln, ref)
            for m in weapon_re.finditer(ln):
                add("WEAPON", m.group(0), ln, ref)
            for m in location_re.finditer(ln):
                add("LOCATION", m.group(0), ln, ref)
            for m in person_label_re.finditer(ln):
                add("PERSON", m.group(1), ln, ref)
            for m in titled_person_re.finditer(ln):
                add("PERSON", m.group(1), ln, ref)
            for m in datetime_re.finditer(ln):
                val = m.group(0).strip()
                if re.search(r"\d{1,2}:\d{2}", val):
                    add("DATETIME", val, ln, ref)

    return results
