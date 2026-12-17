import re
from typing import Any, Dict, List
from app.models import EvidenceFile
from app.services.gemini_client import gemini_service


def detect_witness_inconsistencies(witness_files: List[EvidenceFile]) -> List[Dict[str, Any]]:
    """Compare all uploaded witness statements to surface timeline, description, or action conflicts."""
    if len(witness_files) < 2:
        return []

    if gemini_service.is_live:
        combined = []
        for wf in witness_files:
            combined.append(f"=== WITNESS FILE: {wf.filename} ===\n{(wf.raw_text or '')[:4500]}")
        sys_prompt = (
            "You are a forensic investigative analyst comparing witness statements. "
            "Identify ONLY genuine contradictions between witnesses in timelines, clothing/vehicle descriptions, "
            "locations, or actions. Return JSON object with key 'inconsistencies' as a list of objects with keys: "
            "topic, severity (HIGH|MEDIUM|LOW), witness_a_name, witness_a_quote, witness_a_source, "
            "witness_b_name, witness_b_quote, witness_b_source, explanation."
        )
        parsed, _ = gemini_service.generate_json(
            system_prompt=sys_prompt,
            user_prompt="\n\n".join(combined),
            temperature=0.0,
        )
        if isinstance(parsed, dict) and isinstance(parsed.get("inconsistencies"), list):
            valid = []
            for item in parsed["inconsistencies"]:
                sev = str(item.get("severity", "MEDIUM")).upper()
                if sev not in {"HIGH", "MEDIUM", "LOW"}:
                    sev = "MEDIUM"
                if item.get("witness_a_quote") and item.get("witness_b_quote"):
                    valid.append(
                        {
                            "topic": str(item.get("topic", "Statement Discrepancy"))[:200],
                            "severity": sev,
                            "witness_a_name": str(item.get("witness_a_name", "Witness A"))[:140],
                            "witness_a_quote": str(item.get("witness_a_quote", ""))[:600],
                            "witness_a_source": str(item.get("witness_a_source", ""))[:240],
                            "witness_b_name": str(item.get("witness_b_name", "Witness B"))[:140],
                            "witness_b_quote": str(item.get("witness_b_quote", ""))[:600],
                            "witness_b_source": str(item.get("witness_b_source", ""))[:240],
                            "explanation": str(item.get("explanation", ""))[:600],
                        }
                    )
            if valid:
                return valid

    return _deterministic_inconsistency_check(witness_files)


def _extract_witness_name(wf: EvidenceFile) -> str:
    txt = wf.raw_text or ""
    m = re.search(r"(?:Witness(?:\s+Name)?|Name|Statement\s+of)\s*[:\-]\s*([A-Z][a-zA-Z\s\.]{2,40})", txt)
    if m:
        return m.group(1).strip().splitlines()[0]
    return wf.filename.replace("_", " ").rsplit(".", 1)[0]


def _sentences(text: str) -> List[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text or "") if len(s.strip()) > 15]


def _deterministic_inconsistency_check(witness_files: List[EvidenceFile]) -> List[Dict[str, Any]]:
    findings: List[Dict[str, Any]] = []
    colors = {"black", "white", "silver", "grey", "gray", "red", "blue", "green", "yellow", "dark"}
    vehicles = {"sedan", "suv", "hatchback", "bike", "motorcycle", "scooter", "van", "car", "auto"}
    weapons = {"knife", "pistol", "revolver", "rod", "crowbar", "hammer", "gun", "unarmed"}
    time_re = re.compile(r"\b(\d{1,2}:\d{2}\s*(?:AM|PM)?)\b", re.IGNORECASE)
    count_re = re.compile(r"\b(one|two|three|four|single|alone|1|2|3|4)\s+(?:men|males|persons|suspects|assailants|people|riders)\b", re.IGNORECASE)

    parsed = [
        {
            "name": _extract_witness_name(wf),
            "file": wf.filename,
            "sents": _sentences(wf.raw_text or ""),
        }
        for wf in witness_files
    ]

    for i in range(len(parsed)):
        for j in range(i + 1, len(parsed)):
            wa, wb = parsed[i], parsed[j]

            # 1. Vehicle / Clothing color conflict
            for sa in wa["sents"]:
                la = sa.lower()
                ca = [c for c in colors if re.search(rf"\b{c}\b", la)]
                va = [v for v in vehicles if re.search(rf"\b{v}\b", la)]
                if not ca or not (va or "jacket" in la or "hoodie" in la or "shirt" in la):
                    continue
                for sb in wb["sents"]:
                    lb = sb.lower()
                    cb = [c for c in colors if re.search(rf"\b{c}\b", lb)]
                    vb = [v for v in vehicles if re.search(rf"\b{v}\b", lb)]
                    shared_obj = (set(va) & set(vb)) or (
                        {"jacket", "hoodie", "shirt"} & set(la.split()) & set(lb.split())
                    )
                    if cb and shared_obj and set(ca) != set(cb):
                        findings.append(
                            {
                                "topic": f"Conflicting Visual Description ({', '.join(sorted(shared_obj)).title()})",
                                "severity": "HIGH",
                                "witness_a_name": wa["name"],
                                "witness_a_quote": sa,
                                "witness_a_source": f"{wa['file']} (Page 1)",
                                "witness_b_name": wb["name"],
                                "witness_b_quote": sb,
                                "witness_b_source": f"{wb['file']} (Page 1)",
                                "explanation": (
                                    f"{wa['name']} describes {', '.join(ca)} whereas "
                                    f"{wb['name']} reports {', '.join(cb)} for the same subject/vehicle."
                                ),
                            }
                        )
                        break

            # 2. Suspect count conflict
            for sa in wa["sents"]:
                ma = count_re.search(sa)
                if not ma:
                    continue
                for sb in wb["sents"]:
                    mb = count_re.search(sb)
                    if mb and ma.group(1).lower() != mb.group(1).lower():
                        findings.append(
                            {
                                "topic": "Suspect Count Discrepancy",
                                "severity": "HIGH",
                                "witness_a_name": wa["name"],
                                "witness_a_quote": sa,
                                "witness_a_source": f"{wa['file']} (Page 1)",
                                "witness_b_name": wb["name"],
                                "witness_b_quote": sb,
                                "witness_b_source": f"{wb['file']} (Page 1)",
                                "explanation": (
                                    f"Witnesses disagree on number of perpetrators: '{ma.group(0)}' vs '{mb.group(0)}'."
                                ),
                            }
                        )
                        break

            # 3. Weapon conflict
            for sa in wa["sents"]:
                w1 = [w for w in weapons if re.search(rf"\b{w}\b", sa.lower())]
                if not w1:
                    continue
                for sb in wb["sents"]:
                    w2 = [w for w in weapons if re.search(rf"\b{w}\b", sb.lower())]
                    if w2 and set(w1) != set(w2):
                        findings.append(
                            {
                                "topic": "Weapon / Threat Observation Conflict",
                                "severity": "MEDIUM",
                                "witness_a_name": wa["name"],
                                "witness_a_quote": sa,
                                "witness_a_source": f"{wa['file']} (Page 1)",
                                "witness_b_name": wb["name"],
                                "witness_b_quote": sb,
                                "witness_b_source": f"{wb['file']} (Page 1)",
                                "explanation": (
                                    f"Conflicting weapon accounts: {', '.join(w1)} vs {', '.join(w2)}."
                                ),
                            }
                        )
                        break

            # 4. Timestamp conflict on same event keywords
            for sa in wa["sents"]:
                ta = time_re.findall(sa)
                if not ta:
                    continue
                for sb in wb["sents"]:
                    tb = time_re.findall(sb)
                    if tb and ta[0].upper() != tb[0].upper():
                        common_ctx = (
                            set(re.findall(r"[a-z]{5,}", sa.lower()))
                            & set(re.findall(r"[a-z]{5,}", sb.lower()))
                        )
                        if len(common_ctx) >= 2:
                            findings.append(
                                {
                                    "topic": "Event Timeline Discrepancy",
                                    "severity": "MEDIUM",
                                    "witness_a_name": wa["name"],
                                    "witness_a_quote": sa,
                                    "witness_a_source": f"{wa['file']} (Page 1)",
                                    "witness_b_name": wb["name"],
                                    "witness_b_quote": sb,
                                    "witness_b_source": f"{wb['file']} (Page 1)",
                                    "explanation": (
                                        f"Reported times diverge ({ta[0]} vs {tb[0]}) regarding overlapping event details ({', '.join(sorted(list(common_ctx))[:3])})."
                                    ),
                                }
                            )
                            break

    # Deduplicate by topic+quotes
    deduped: List[Dict[str, Any]] = []
    seen = set()
    for f in findings:
        key = (f["topic"], f["witness_a_quote"][:60], f["witness_b_quote"][:60])
        if key not in seen:
            seen.add(key)
            deduped.append(f)
    return deduped
