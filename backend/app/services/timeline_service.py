from datetime import datetime, timedelta
import re
from typing import Any, Dict, List, Optional
from app.models import Case, CCTVAnalysisLog, EvidenceFile


SOURCE_TYPE_MAP = {
    "FIR_PDF": "FIR",
    "FORENSIC_PDF": "FORENSIC",
    "WITNESS_STATEMENT": "WITNESS",
    "CRIME_SCENE_IMAGE": "CCTV",
    "CCTV_VIDEO": "CCTV",
}


def _parse_base_date(incident_date: str) -> datetime:
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(incident_date.strip()[:10], fmt)
        except ValueError:
            continue
    return datetime(2026, 11, 14)


def _parse_time_from_line(line: str, base_date: datetime) -> Optional[datetime]:
    # Full ISO datetime e.g. 2026-11-14 21:40 or 2026-11-14T21:40
    iso_m = re.search(r"(\d{4}-\d{2}-\d{2})[T\s]+(\d{1,2}:\d{2})(?::(\d{2}))?", line)
    if iso_m:
        dt_str = f"{iso_m.group(1)} {iso_m.group(2)}"
        try:
            return datetime.strptime(dt_str, "%Y-%m-%d %H:%M")
        except ValueError:
            pass

    # Time with AM/PM or 24h HH:MM
    t_m = re.search(r"\b(\d{1,2}):(\d{2})(?::\d{2})?\s*(AM|PM|hrs|IST)?\b", line, re.IGNORECASE)
    if not t_m:
        return None
    hour = int(t_m.group(1))
    minute = int(t_m.group(2))
    mer = (t_m.group(3) or "").upper()
    if hour > 23 or minute > 59:
        return None
    if mer == "PM" and hour < 12:
        hour += 12
    elif mer == "AM" and hour == 12:
        hour = 0
    return base_date.replace(hour=hour, minute=minute, second=0, microsecond=0)


def reconstruct_case_timeline(
    case: Case,
    evidence_files: List[EvidenceFile],
    cctv_logs: List[CCTVAnalysisLog],
    blind_spot_threshold_minutes: int = 25,
) -> List[Dict[str, Any]]:
    """Merge and sort timestamps across FIR, forensic, witness, and CCTV sources, flagging blind spots."""
    base_date = _parse_base_date(case.incident_date)
    raw_events: List[Dict[str, Any]] = []

    for ef in evidence_files:
        src_type = SOURCE_TYPE_MAP.get(ef.file_type, "FIR")
        text = ef.raw_text or ""
        for idx, line in enumerate(text.splitlines()):
            ln = line.strip()
            if len(ln) < 12:
                continue
            dt = _parse_time_from_line(ln, base_date)
            if dt is None:
                continue
            # Clean title from line
            clean = re.sub(r"^\[\d{4}-\d{2}-\d{2}[^\]]*\]\s*", "", ln)
            title = clean[:85] + ("..." if len(clean) > 85 else "")
            raw_events.append(
                {
                    "dt": dt,
                    "event_timestamp": dt.strftime("%Y-%m-%dT%H:%M:%S"),
                    "display_time": dt.strftime("%Y-%m-%d %H:%M"),
                    "source_type": src_type,
                    "source_ref": f"{ef.filename} (Line {idx + 1})",
                    "title": title,
                    "description": clean[:400],
                    "is_blind_spot": False,
                    "gap_minutes": None,
                }
            )

    file_lookup = {ef.id: ef.filename for ef in evidence_files}
    for log in cctv_logs:
        # Anchor CCTV clips around base_date 21:00 if not explicit in summary, or use parsed time from summary
        dt = _parse_time_from_line(log.summary or "", base_date)
        if dt is None:
            dt = base_date.replace(hour=21, minute=30, second=0) + timedelta(seconds=int(log.timestamp_sec))
        fname = file_lookup.get(log.evidence_file_id, f"CCTV_File_{log.evidence_file_id}")
        raw_events.append(
            {
                "dt": dt,
                "event_timestamp": dt.strftime("%Y-%m-%dT%H:%M:%S"),
                "display_time": dt.strftime("%Y-%m-%d %H:%M:%S"),
                "source_type": "CCTV",
                "source_ref": f"{fname} ({log.timestamp_label})",
                "title": f"CCTV Frame #{log.frame_number}: {log.timestamp_label}",
                "description": log.summary[:400],
                "is_blind_spot": False,
                "gap_minutes": None,
            }
        )

    # Deduplicate near-identical timestamp+title events
    raw_events.sort(key=lambda e: e["dt"])
    deduped: List[Dict[str, Any]] = []
    seen = set()
    for ev in raw_events:
        sig = (ev["display_time"], ev["source_type"], ev["title"][:35].lower())
        if sig not in seen:
            seen.add(sig)
            deduped.append(ev)

    # Insert explicit unaccounted BLIND SPOT markers for gaps >= threshold
    final_timeline: List[Dict[str, Any]] = []
    for idx, ev in enumerate(deduped):
        if idx > 0:
            prev = deduped[idx - 1]
            gap_mins = int((ev["dt"] - prev["dt"]).total_seconds() // 60)
            if gap_mins >= blind_spot_threshold_minutes:
                mid_dt = prev["dt"] + timedelta(minutes=gap_mins // 2)
                final_timeline.append(
                    {
                        "event_timestamp": mid_dt.strftime("%Y-%m-%dT%H:%M:%S"),
                        "display_time": f"{prev['dt'].strftime('%H:%M')} – {ev['dt'].strftime('%H:%M')}",
                        "source_type": "BLIND_SPOT",
                        "source_ref": "Automated Gap Detector",
                        "title": f"UNACCOUNTED BLIND SPOT ({gap_mins} mins)",
                        "description": (
                            f"No verified FIR, CCTV, forensic, or witness record covers the "
                            f"{gap_mins}-minute window between '{prev['source_ref']}' and '{ev['source_ref']}'."
                        ),
                        "is_blind_spot": True,
                        "gap_minutes": gap_mins,
                    }
                )
        final_timeline.append(
            {
                "event_timestamp": ev["event_timestamp"],
                "display_time": ev["display_time"],
                "source_type": ev["source_type"],
                "source_ref": ev["source_ref"],
                "title": ev["title"],
                "description": ev["description"],
                "is_blind_spot": False,
                "gap_minutes": None,
            }
        )

    return final_timeline
