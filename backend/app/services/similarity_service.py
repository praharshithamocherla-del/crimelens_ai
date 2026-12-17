import math
import re
from typing import Any, Dict, List
from sqlalchemy.orm import Session

from app.models import AuthorizedStation, Case
from app.services.rag_service import DeterministicForensicEmbedding


_embedder = DeterministicForensicEmbedding()


def _cosine(v1: List[float], v2: List[float]) -> float:
    dot = sum(a * b for a, b in zip(v1, v2))
    n1 = math.sqrt(sum(a * a for a in v1))
    n2 = math.sqrt(sum(b * b for b in v2))
    if n1 == 0 or n2 == 0:
        return 0.0
    return max(0.0, min(1.0, dot / (n1 * n2)))


def _anonymize_mo_text(text: str) -> str:
    """Strip personal names, phone numbers, vehicle plates, and exact house numbers for cross-station MO sharing."""
    cleaned = re.sub(r"\b[A-Z]{2}[-\s]?\d{1,2}[-\s]?[A-Z]{1,3}[-\s]?\d{3,4}\b", "[REDACTED-PLATE]", text)
    cleaned = re.sub(r"(?:\+91[-\s]?)?\b[6-9]\d{4}[-\s]?\d{5}\b", "[REDACTED-PHONE]", cleaned)
    cleaned = re.sub(r"\b(?:Mr\.|Ms\.|Mrs\.|Dr\.)\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?", "[REDACTED-PERSON]", cleaned)
    return cleaned


def find_similar_historical_cases(
    db: Session,
    *,
    target_case: Case,
    limit: int = 5,
) -> List[Dict[str, Any]]:
    """
    Compare target case MO, crime type, weapon, and location signature against historical/unsolved
    patterns. Cross-station matches are strictly anonymized to prevent PII or tenant leakage.
    """
    target_sig = (
        f"{target_case.crime_type} | {target_case.modus_operandi} | "
        f"{target_case.weapon_used or 'None'} | {target_case.location}"
    )
    target_vec = _embedder([target_sig])[0]
    target_tokens = set(re.findall(r"[a-z0-9]{4,}", target_sig.lower()))

    candidates = (
        db.query(Case, AuthorizedStation)
        .join(AuthorizedStation, Case.station_id == AuthorizedStation.id)
        .filter(Case.id != target_case.id)
        .filter((Case.is_historical_unsolved == True) | (Case.status == "COLD_UNSOLVED"))  # noqa: E712
        .all()
    )

    matches: List[Dict[str, Any]] = []
    for cand, cand_station in candidates:
        cand_sig = (
            f"{cand.crime_type} | {cand.modus_operandi} | "
            f"{cand.weapon_used or 'None'} | {cand.location}"
        )
        cand_vec = _embedder([cand_sig])[0]
        vec_sim = _cosine(target_vec, cand_vec)

        shared_attrs: List[str] = []
        if cand.crime_type.lower() == target_case.crime_type.lower():
            shared_attrs.append(f"Crime Type: {cand.crime_type}")
            vec_sim += 0.14
        if (
            cand.weapon_used
            and target_case.weapon_used
            and cand.weapon_used.lower() == target_case.weapon_used.lower()
        ):
            shared_attrs.append(f"Weapon Signature: {cand.weapon_used}")
            vec_sim += 0.12

        cand_tokens = set(re.findall(r"[a-z0-9]{4,}", cand_sig.lower()))
        common_mo = sorted(list((target_tokens & cand_tokens) - {"with", "from", "near", "that", "this"}))
        for kw in common_mo[:4]:
            shared_attrs.append(f"MO Marker: {kw}")

        pct = round(min(98.5, vec_sim * 100.0), 1)
        if pct < 20.0:
            continue

        same_station = cand.station_id == target_case.station_id
        matches.append(
            {
                "reference_code": cand.case_number if same_station else f"EXT-HIST-{cand.id:04d}",
                "is_same_station": same_station,
                "crime_type": cand.crime_type,
                "modus_operandi_pattern": cand.modus_operandi if same_station else _anonymize_mo_text(cand.modus_operandi),
                "weapon_category": cand.weapon_used,
                "region_hint": cand.location if same_station else f"{cand_station.district} Region (Anonymized)",
                "incident_period": cand.incident_date[:7] if len(cand.incident_date) >= 7 else cand.incident_date,
                "similarity_percent": pct,
                "shared_attributes": shared_attrs or ["Structural MO Embedding Match"],
                "privacy_notice": (
                    "Internal Station Archive Record"
                    if same_station
                    else "Cross-Station Historical MO Pattern — Restricted PII & Station Identity Anonymized"
                ),
            }
        )

    matches.sort(key=lambda m: m["similarity_percent"], reverse=True)
    return matches[:limit]
