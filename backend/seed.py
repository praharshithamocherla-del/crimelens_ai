"""
Idempotent database & ChromaDB seed script for CrimeLens AI.
Populates Department HQ (SUPER_ADMIN), two completely isolated police stations
(PS-VJA-CENTRAL and PS-HYD-CYBER), officers, realistic FIR/forensic PDFs,
conflicting witness statements, OpenCV-generated CCTV frames, timelines, and historical unsolved cases.
"""

from io import BytesIO
import json
from pathlib import Path
import sys

import cv2
import numpy as np
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

# Ensure backend directory is importable
BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.auth import hash_secret, record_audit_log
from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.models import (
    AuditLog,
    AuthorizedStation,
    CCTVAnalysisLog,
    Case,
    EvidenceFile,
    ExtractedEntity,
    Officer,
    TimelineEvent,
    WitnessInconsistency,
)
from app.services.cctv_service import process_cctv_or_image
from app.services.evidence_parser import extract_entities_from_pages, parse_document_pages
from app.services.inconsistency_service import detect_witness_inconsistencies
from app.services.rag_service import rag_service
from app.services.timeline_service import reconstruct_case_timeline


def _make_pdf_bytes(title: str, body_lines: list[str]) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4)
    styles = getSampleStyleSheet()
    story = [Paragraph(f"<b>{title}</b>", styles["Heading2"]), Spacer(1, 8)]
    for line in body_lines:
        story.append(Paragraph(line.replace("&", "&amp;"), styles["Normal"]))
        story.append(Spacer(1, 4))
    doc.build(story)
    return buf.getvalue()


def _make_synthetic_cctv_video(dest_path: Path, label: str, night: bool = True) -> None:
    """Create a realistic synthetic 3-second AVI/MP4 surveillance clip using OpenCV."""
    width, height = 640, 360
    fourcc = cv2.VideoWriter_fourcc(*"MJPG")
    avi_path = dest_path.with_suffix(".avi")
    writer = cv2.VideoWriter(str(avi_path), fourcc, 10.0, (width, height))
    try:
        for f in range(30):
            bg_val = 28 if night else 185
            frame = np.full((height, width, 3), bg_val, dtype=np.uint8)
            # Roadway & curb lines
            cv2.rectangle(frame, (0, 220), (width, height), (45, 48, 52), -1)
            cv2.line(frame, (0, 220), (width, 220), (140, 140, 150), 2)
            # Storefront shutter
            cv2.rectangle(frame, (180, 60), (460, 218), (65, 72, 82), -1)
            cv2.rectangle(frame, (180, 60), (460, 218), (120, 130, 145), 2)
            # Moving vehicle silhouette
            vx = 40 + f * 14
            cv2.rectangle(frame, (vx, 238), (vx + 135, 295), (20, 24, 30), -1)
            cv2.circle(frame, (vx + 28, 296), 14, (15, 15, 15), -1)
            cv2.circle(frame, (vx + 108, 296), 14, (15, 15, 15), -1)
            cv2.circle(frame, (vx + 132, 260), 6, (180, 240, 255), -1)
            # Suspect figure near shutter
            px = 260 + (f // 3) * 4
            cv2.rectangle(frame, (px, 145), (px + 26, 216), (35, 45, 70), -1)
            cv2.circle(frame, (px + 13, 132), 11, (160, 140, 125), -1)
            # Timestamp HUD overlay
            cv2.putText(
                frame,
                f"CAM-04 | {label} | 00:00:{f // 10:02d}",
                (16, 28),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.65,
                (0, 255, 180),
                2,
            )
            writer.write(frame)
    finally:
        writer.release()
    if avi_path != dest_path:
        if dest_path.exists():
            dest_path.unlink()
        avi_path.rename(dest_path)


def _make_synthetic_scene_image(dest_path: Path, banner: str) -> None:
    img = np.full((360, 640, 3), 210, dtype=np.uint8)
    cv2.rectangle(img, (40, 50), (600, 310), (35, 42, 58), -1)
    cv2.rectangle(img, (80, 90), (260, 240), (70, 88, 120), -1)
    cv2.rectangle(img, (320, 110), (550, 260), (52, 66, 85), -1)
    cv2.putText(img, banner, (55, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (20, 40, 120), 2)
    cv2.putText(img, "EVIDENCE TERMINAL / ROUTER LOG", (330, 185), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (0, 230, 190), 2)
    cv2.imwrite(str(dest_path), img)


def _ingest_doc(
    db,
    *,
    station_id: int,
    case: Case,
    officer_id: int,
    filename: str,
    file_type: str,
    content_bytes: bytes,
):
    settings = get_settings()
    case_dir = settings.resolved_upload_dir / str(station_id) / str(case.id)
    case_dir.mkdir(parents=True, exist_ok=True)
    dest = case_dir / filename
    dest.write_bytes(content_bytes)

    pages = parse_document_pages(dest)
    raw_text = "\n\n".join(p["text"] for p in pages)
    ev = EvidenceFile(
        station_id=station_id,
        case_id=case.id,
        filename=filename,
        file_type=file_type,
        storage_path=str(dest),
        raw_text=raw_text,
        page_count=max(1, len(pages)),
        uploaded_by_officer_id=officer_id,
    )
    db.add(ev)
    db.flush()

    rag_service.index_document_chunks(
        station_id=station_id,
        case_id=case.id,
        evidence_file_id=ev.id,
        filename=filename,
        file_type=file_type,
        chunks=pages,
    )
    for ent in extract_entities_from_pages(pages, filename):
        db.add(
            ExtractedEntity(
                station_id=station_id,
                case_id=case.id,
                evidence_file_id=ev.id,
                entity_type=ent["entity_type"],
                value=ent["value"],
                normalized_value=ent["normalized_value"],
                context_snippet=ent["context_snippet"],
                source_ref=ent["source_ref"],
            )
        )
    db.flush()
    return ev


def _ingest_cctv(
    db,
    *,
    station_id: int,
    case: Case,
    officer_id: int,
    filename: str,
    file_type: str,
    is_video: bool,
    label: str,
):
    settings = get_settings()
    case_dir = settings.resolved_upload_dir / str(station_id) / str(case.id)
    case_dir.mkdir(parents=True, exist_ok=True)
    dest = case_dir / filename
    if is_video:
        _make_synthetic_cctv_video(dest, label=label, night=True)
    else:
        _make_synthetic_scene_image(dest, banner=label)

    ev = EvidenceFile(
        station_id=station_id,
        case_id=case.id,
        filename=filename,
        file_type=file_type,
        storage_path=str(dest),
        raw_text="",
        page_count=1,
        uploaded_by_officer_id=officer_id,
    )
    db.add(ev)
    db.flush()

    frames_dir = case_dir / "frames"
    entries = process_cctv_or_image(file_path=dest, frames_dir=frames_dir, is_video=is_video, max_frames=3)
    rag_chunks = []
    texts = []
    for entry in entries:
        db.add(
            CCTVAnalysisLog(
                station_id=station_id,
                case_id=case.id,
                evidence_file_id=ev.id,
                frame_number=entry["frame_number"],
                timestamp_sec=entry["timestamp_sec"],
                timestamp_label=entry["timestamp_label"],
                frame_image_path=entry["frame_image_path"],
                objects_detected=entry["objects_detected_json"],
                persons_detected=entry["persons_detected_json"],
                vehicles_detected=entry["vehicles_detected_json"],
                clothing_notes=entry["clothing_notes"],
                anomalies=entry["anomalies"],
                summary=entry["summary"],
                confidence=entry["confidence"],
            )
        )
        desc = (
            f"CCTV/Scene log at {entry['timestamp_label']}: {entry['summary']} "
            f"Persons: {entry['persons_detected_json']}. Vehicles: {entry['vehicles_detected_json']}."
        )
        texts.append(desc)
        rag_chunks.append({"page_or_timestamp": entry["timestamp_label"], "text": desc})

    ev.raw_text = "\n".join(texts)
    rag_service.index_document_chunks(
        station_id=station_id,
        case_id=case.id,
        evidence_file_id=ev.id,
        filename=filename,
        file_type=file_type,
        chunks=rag_chunks,
    )
    db.flush()


def _finalize_case_analytics(db, station_id: int, case: Case) -> None:
    files = db.query(EvidenceFile).filter(EvidenceFile.case_id == case.id, EvidenceFile.station_id == station_id).all()
    cctv = db.query(CCTVAnalysisLog).filter(CCTVAnalysisLog.case_id == case.id, CCTVAnalysisLog.station_id == station_id).all()
    witnesses = [f for f in files if f.file_type == "WITNESS_STATEMENT"]
    if len(witnesses) >= 2:
        for item in detect_witness_inconsistencies(witnesses):
            db.add(
                WitnessInconsistency(
                    station_id=station_id,
                    case_id=case.id,
                    topic=item["topic"],
                    severity=item["severity"],
                    witness_a_name=item["witness_a_name"],
                    witness_a_quote=item["witness_a_quote"],
                    witness_a_source=item["witness_a_source"],
                    witness_b_name=item["witness_b_name"],
                    witness_b_quote=item["witness_b_quote"],
                    witness_b_source=item["witness_b_source"],
                    explanation=item["explanation"],
                    is_verified_by_io=False,
                )
            )

    for ev in reconstruct_case_timeline(case, files, cctv):
        db.add(
            TimelineEvent(
                station_id=station_id,
                case_id=case.id,
                event_timestamp=ev["event_timestamp"],
                display_time=ev["display_time"],
                source_type=ev["source_type"],
                source_ref=ev["source_ref"],
                title=ev["title"],
                description=ev["description"],
                is_blind_spot=ev["is_blind_spot"],
                gap_minutes=ev["gap_minutes"],
            )
        )


def seed_database() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(AuthorizedStation).count() > 0:
            print("Database already seeded. Skipping duplicate seed.")
            return

        # 1. Department HQ & SUPER_ADMIN
        hq = AuthorizedStation(
            station_code="HQ-DEPT",
            station_name="State Police Headquarters Command",
            district="State HQ",
            is_active=True,
            station_access_key_hash=hash_secret("HQ-KEY-2026-ALPHA"),
        )
        db.add(hq)
        db.flush()

        super_admin = Officer(
            station_id=hq.id,
            badge_id="BADGE-HQ-001",
            full_name="DGP Arvind Menon",
            rank="Director General (HQ)",
            role="SUPER_ADMIN",
            password_hash=hash_secret("HqAdmin@2026"),
            is_active=True,
        )
        db.add(super_admin)

        # 2. Authorized Station 1: PS-VJA-CENTRAL
        vja = AuthorizedStation(
            station_code="PS-VJA-CENTRAL",
            station_name="Vijayawada Central Law & Order PS",
            district="NTR Vijayawada",
            is_active=True,
            station_access_key_hash=hash_secret("VJA-KEY-7741-BRAVO"),
        )
        db.add(vja)
        db.flush()

        vja_sho = Officer(
            station_id=vja.id,
            badge_id="SHO-VJA-101",
            full_name="Inspector Raghavendra Rao",
            rank="Inspector (SHO)",
            role="STATION_SHO",
            password_hash=hash_secret("ShoVja@2026"),
            is_active=True,
        )
        vja_io = Officer(
            station_id=vja.id,
            badge_id="IO-VJA-204",
            full_name="SI Kavya Sharma",
            rank="Sub-Inspector",
            role="INVESTIGATING_OFFICER",
            password_hash=hash_secret("IoVja@2026"),
            is_active=True,
        )
        db.add_all([vja_sho, vja_io])
        db.flush()

        # VJA Active Case
        vja_case = Case(
            station_id=vja.id,
            case_number="VJA-FIR-2026-0118",
            title="Benz Circle Jewellery Vault Burglary & Guard Assault",
            crime_type="Aggravated Commercial Burglary",
            modus_operandi=(
                "Late-night rear shutter hydraulic cutter breach, external CCTV DVR power cable cut, "
                "security guard assaulted with steel rod, getaway vehicle staged in service lane."
            ),
            weapon_used="Steel Rod",
            location="Benz Circle Jewellery Plaza, MG Road, Vijayawada",
            incident_date="2026-11-14",
            status="UNDER_REVIEW",
            is_historical_unsolved=False,
            assigned_officer_id=vja_io.id,
            summary=(
                "Armed burglary at Benz Circle Jewellery Plaza on 2026-11-14 night. "
                "Approximately 4.2 kg gold bullion reported missing; night watchman injured near rear loading bay."
            ),
        )
        db.add(vja_case)
        db.flush()

        vja_fir_pdf = _make_pdf_bytes(
            "FIRST INFORMATION REPORT — PS-VJA-CENTRAL — VJA-FIR-2026-0118",
            [
                "Police Station: Vijayawada Central Law & Order PS (PS-VJA-CENTRAL)",
                "Complainant: Mr. Srinivas Gupta (Store Manager, Benz Circle Jewellery Plaza)",
                "Incident Date: 2026-11-14 | Reported Time: 23:15 hrs",
                "2026-11-14 21:30 - Store closed and main vault digital lock armed by Mr. Srinivas Gupta.",
                "2026-11-14 21:42 - Night Guard Ramulu Naidu heard metallic scraping near Benz Circle Rear Service Road.",
                "2026-11-14 22:40 - Police Control Room received emergency distress call from +91-98480-11223.",
                "Suspect Vehicle Noted in Preliminary Report: Dark sedan bearing partial plate AP-16-CK-4491 spotted turning onto MG Road.",
                "Weapon Recovered at Scene: 18-inch heavy steel rod and hydraulic bolt cutter abandoned beside rear shutter.",
                "Suspect Phone Tower Dump Lead: Unregistered prepaid SIM +91-99512-88741 pinged Benz Circle Tower at 21:44 hrs.",
            ],
        )
        _ingest_doc(
            db,
            station_id=vja.id,
            case=vja_case,
            officer_id=vja_io.id,
            filename="FIR_VJA_2026_0118.pdf",
            file_type="FIR_PDF",
            content_bytes=vja_fir_pdf,
        )

        vja_fsl_pdf = _make_pdf_bytes(
            "FORENSIC SCIENCE LAB (FSL) REPORT — VJA-FIR-2026-0118",
            [
                "Lab Reference: AP-FSL-2026-8841 | Examining Officer: Dr. Anitha Varma",
                "2026-11-14 23:35 - Forensic team swabbed latent prints and blood traces from the abandoned steel rod.",
                "Exhibit A1 (Steel Rod): Contains Type O-positive blood matching Night Guard Ramulu Naidu and partial right-thumb latent print.",
                "Exhibit B2 (DVR Junction Box): Main CCTV power cable cleanly severed at 21:48 hrs; street pole camera CAM-04 remained online.",
                "Exhibit C3 (Tire Tread Cast): Rear service lane mud impression matches 195/65R15 sedan radial tires.",
            ],
        )
        _ingest_doc(
            db,
            station_id=vja.id,
            case=vja_case,
            officer_id=vja_io.id,
            filename="FSL_Lab_Report_VJA_0118.pdf",
            file_type="FORENSIC_PDF",
            content_bytes=vja_fsl_pdf,
        )

        w1_text = (
            "Witness Name: Ramulu Naidu (Night Security Guard)\n"
            "Recorded by: SI Kavya Sharma | Date: 2026-11-15\n\n"
            "At 21:40 PM, I heard the rear shutter lock snap near Benz Circle Jewellery Plaza.\n"
            "I saw two men wearing black hoodies prying the shutter open with a steel rod.\n"
            "One assailant struck my left shoulder with a steel rod and fled toward a black sedan parked with engine idling.\n"
            "The dark car had partial plate AP-16-CK-4491 and sped toward MG Road Junction."
        )
        _ingest_doc(
            db,
            station_id=vja.id,
            case=vja_case,
            officer_id=vja_io.id,
            filename="Witness_1_Ramulu_Naidu.txt",
            file_type="WITNESS_STATEMENT",
            content_bytes=w1_text.encode("utf-8"),
        )

        w2_text = (
            "Witness Name: Prakash Rao (Late-Night Pharmacy Attendant)\n"
            "Recorded by: SI Kavya Sharma | Date: 2026-11-15\n\n"
            "I stepped outside MedPlus Pharmacy opposite the service lane at 22:05 PM to lock the shutter.\n"
            "I observed one lone assailant carrying a black duffel bag and holding a kitchen knife near the rear alley.\n"
            "He jumped into a silver hatchback parked under the streetlight and drove rapidly toward Eluru Road.\n"
            "I did not see a second suspect anywhere near the plaza."
        )
        _ingest_doc(
            db,
            station_id=vja.id,
            case=vja_case,
            officer_id=vja_io.id,
            filename="Witness_2_Prakash_Rao.txt",
            file_type="WITNESS_STATEMENT",
            content_bytes=w2_text.encode("utf-8"),
        )

        _ingest_cctv(
            db,
            station_id=vja.id,
            case=vja_case,
            officer_id=vja_io.id,
            filename="CAM04_BenzCircle_2145.avi",
            file_type="CCTV_VIDEO",
            is_video=True,
            label="BENZ CIRCLE REAR LANE",
        )

        _finalize_case_analytics(db, vja.id, vja_case)

        # VJA Historical Unsolved Case (Same Station)
        vja_cold = Case(
            station_id=vja.id,
            case_number="VJA-COLD-2024-0042",
            title="MG Road Bullion Showroom Rear-Shutter Burglary",
            crime_type="Aggravated Commercial Burglary",
            modus_operandi=(
                "Late-night rear shutter hydraulic cutter breach, CCTV DVR power cable cut, "
                "two suspects in dark hoodies escaping in a staged sedan."
            ),
            weapon_used="Steel Rod",
            location="MG Road Commercial Complex, Vijayawada",
            incident_date="2024-08-19",
            status="COLD_UNSOLVED",
            is_historical_unsolved=True,
            assigned_officer_id=vja_io.id,
            summary="Unsolved 2024 bullion showroom burglary sharing identical DVR-cut and hydraulic-breach MO.",
        )
        db.add(vja_cold)

        # 3. Authorized Station 2: PS-HYD-CYBER (Strictly Isolated Tenant)
        hyd = AuthorizedStation(
            station_code="PS-HYD-CYBER",
            station_name="Hyderabad Cyber Crime Police Station",
            district="Hyderabad Commissionerate",
            is_active=True,
            station_access_key_hash=hash_secret("HYD-KEY-9920-DELTA"),
        )
        db.add(hyd)
        db.flush()

        hyd_sho = Officer(
            station_id=hyd.id,
            badge_id="SHO-HYD-301",
            full_name="Inspector Vikramaditya Nair",
            rank="Inspector (SHO)",
            role="STATION_SHO",
            password_hash=hash_secret("ShoHyd@2026"),
            is_active=True,
        )
        hyd_io = Officer(
            station_id=hyd.id,
            badge_id="IO-HYD-408",
            full_name="SI Meera Deshmukh",
            rank="Sub-Inspector",
            role="INVESTIGATING_OFFICER",
            password_hash=hash_secret("IoHyd@2026"),
            is_active=True,
        )
        db.add_all([hyd_sho, hyd_io])
        db.flush()

        hyd_case = Case(
            station_id=hyd.id,
            case_number="HYD-CYB-2026-0509",
            title="FinTech Corporate BEC & Mule UPI Network Fraud",
            crime_type="Cyber Financial Fraud",
            modus_operandi=(
                "Spoofed CFO email domain paired with malicious Android APK, rapid layering across 14 mule bank accounts "
                "and ATM cash-out in Madhapur."
            ),
            weapon_used="Malicious APK / Phishing Domain",
            location="HITEC City Cyber Towers, Madhapur, Hyderabad",
            incident_date="2026-12-02",
            status="OPEN",
            is_historical_unsolved=False,
            assigned_officer_id=hyd_io.id,
            summary="Rs. 48.5 Lakh unauthorized wire & UPI mule drain from Deccan Logistics Pvt Ltd treasury.",
        )
        db.add(hyd_case)
        db.flush()

        hyd_fir_pdf = _make_pdf_bytes(
            "FIRST INFORMATION REPORT — PS-HYD-CYBER — HYD-CYB-2026-0509",
            [
                "Police Station: Hyderabad Cyber Crime Police Station (PS-HYD-CYBER)",
                "Complainant: Ms. Deepika Reddy (VP Finance, Deccan Logistics Pvt Ltd)",
                "Incident Date: 2026-12-02 | Reported Time: 16:40 hrs",
                "2026-12-02 11:10 - Spoofed CFO email received requesting urgent vendor settlement.",
                "2026-12-02 11:45 - Rs. 48,50,000 routed via IMPS/UPI into mule account at Jubilee Hills Branch.",
                "2026-12-02 12:35 - Mule operator withdrew cash at Madhapur Main Road ATM wearing blue helmet.",
                "Suspect Contact Number: +91-91210-44556 traced to unregistered WhatsApp Business profile.",
                "Suspect Getaway Bike: Red Pulsar motorcycle TS-09-EF-7712 seen outside Madhapur ATM.",
            ],
        )
        _ingest_doc(
            db,
            station_id=hyd.id,
            case=hyd_case,
            officer_id=hyd_io.id,
            filename="FIR_HYD_CYB_0509.pdf",
            file_type="FIR_PDF",
            content_bytes=hyd_fir_pdf,
        )

        hyd_w1 = (
            "Witness Name: Karthik Vemuri (Treasury Analyst)\n"
            "Date: 2026-12-03\n\n"
            "At 11:15 AM, I received a WhatsApp voice note from +91-91210-44556 instructing immediate transfer.\n"
            "I noticed a red motorcycle waiting outside the HITEC City Cyber Towers gate."
        )
        _ingest_doc(
            db,
            station_id=hyd.id,
            case=hyd_case,
            officer_id=hyd_io.id,
            filename="Witness_1_Karthik_Vemuri.txt",
            file_type="WITNESS_STATEMENT",
            content_bytes=hyd_w1.encode("utf-8"),
        )

        hyd_w2 = (
            "Witness Name: Naveen Kumar (ATM Security Guard)\n"
            "Date: 2026-12-03\n\n"
            "At 12:35 PM, two men arrived at Madhapur Main Road ATM on a black scooter.\n"
            "One man in a blue jacket withdrew cash continuously for ten minutes."
        )
        _ingest_doc(
            db,
            station_id=hyd.id,
            case=hyd_case,
            officer_id=hyd_io.id,
            filename="Witness_2_Naveen_Kumar.txt",
            file_type="WITNESS_STATEMENT",
            content_bytes=hyd_w2.encode("utf-8"),
        )

        _ingest_cctv(
            db,
            station_id=hyd.id,
            case=hyd_case,
            officer_id=hyd_io.id,
            filename="ATM_Madhapur_Scene.jpg",
            file_type="CRIME_SCENE_IMAGE",
            is_video=False,
            label="MADHAPUR ATM TERMINAL",
        )
        _finalize_case_analytics(db, hyd.id, hyd_case)

        # Cross-station unsolved case in HYD that matches VJA burglary MO (to showcase anonymized cross-station pattern matching!)
        hyd_cold = Case(
            station_id=hyd.id,
            case_number="HYD-COLD-2025-0211",
            title="Jubilee Hills Vault Power-Cut & Hydraulic Cutter Heist",
            crime_type="Aggravated Commercial Burglary",
            modus_operandi=(
                "Late-night rear shutter hydraulic cutter breach, external CCTV DVR power cable cut by "
                "suspects in dark hoodies using a steel rod, getaway sedan AP-09-ZZ-1102."
            ),
            weapon_used="Steel Rod",
            location="Road No 36 Commercial Plaza, Jubilee Hills, Hyderabad",
            incident_date="2025-10-08",
            status="COLD_UNSOLVED",
            is_historical_unsolved=True,
            assigned_officer_id=hyd_io.id,
            summary="Unsolved 2025 late-night vault heist matching commercial hydraulic cutter MO.",
        )
        db.add(hyd_cold)

        db.commit()

        record_audit_log(
            db,
            action="SYSTEM_SEED_INIT",
            status_val="SUCCESS",
            station_id=hq.id,
            station_code=hq.station_code,
            officer_id=super_admin.id,
            badge_id=super_admin.badge_id,
            resource_type="SYSTEM",
            resource_id="SEED",
            details="Initialized HQ-DEPT, PS-VJA-CENTRAL, and PS-HYD-CYBER demo datasets.",
        )
        print("CrimeLens AI database and ChromaDB seeded successfully!")
    finally:
        db.close()


if __name__ == "__main__":
    seed_database()
