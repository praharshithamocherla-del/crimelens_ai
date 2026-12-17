import json
from pathlib import Path
from typing import List, Optional
import jwt
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.auth import (
    AuthenticatedContext,
    record_audit_log,
    require_roles,
    security_scheme,
)
from app.config import get_settings
from app.database import get_db
from app.models import (
    AuthorizedStation,
    CCTVAnalysisLog,
    Case,
    EvidenceFile,
    ExtractedEntity,
    Officer,
    TimelineEvent,
)
from app.routers.cases_router import get_authorized_case
from app.schemas import CCTVLogResponse, EvidenceFileResponse, ExtractedEntityResponse
from app.services.cctv_service import process_cctv_or_image
from app.services.evidence_parser import extract_entities_from_pages, parse_document_pages
from app.services.rag_service import rag_service
from app.services.timeline_service import reconstruct_case_timeline


router = APIRouter(prefix="/api/cases", tags=["Evidence & CCTV Multimodal"])

VALID_FILE_TYPES = {
    "FIR_PDF",
    "FORENSIC_PDF",
    "WITNESS_STATEMENT",
    "CRIME_SCENE_IMAGE",
    "CCTV_VIDEO",
}


@router.get("/{case_id}/evidence", response_model=List[EvidenceFileResponse])
def list_case_evidence(
    case_id: int,
    ctx: AuthenticatedContext = Depends(require_roles("STATION_SHO", "INVESTIGATING_OFFICER")),
    db: Session = Depends(get_db),
):
    case = get_authorized_case(db, ctx, case_id)
    files = (
        db.query(EvidenceFile)
        .filter(EvidenceFile.case_id == case.id, EvidenceFile.station_id == ctx.station_id)
        .order_by(EvidenceFile.id.desc())
        .all()
    )
    return [
        EvidenceFileResponse(
            id=f.id,
            case_id=f.case_id,
            filename=f.filename,
            file_type=f.file_type,
            page_count=f.page_count,
            uploaded_at=f.uploaded_at,
            raw_text_preview=(f.raw_text or "")[:360],
        )
        for f in files
    ]


@router.post("/{case_id}/evidence/upload", response_model=EvidenceFileResponse, status_code=status.HTTP_201_CREATED)
async def upload_case_evidence(
    case_id: int,
    request: Request,
    file_type: str = Form(...),
    file: UploadFile = File(...),
    ctx: AuthenticatedContext = Depends(require_roles("STATION_SHO", "INVESTIGATING_OFFICER")),
    db: Session = Depends(get_db),
):
    case = get_authorized_case(db, ctx, case_id)
    if case.status == "LOCKED_APPROVED":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Case is locked & approved by SHO. Evidence uploads are disabled.",
        )

    ftype = file_type.strip().upper()
    if ftype not in VALID_FILE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid file_type. Must be one of {sorted(VALID_FILE_TYPES)}",
        )

    settings = get_settings()
    safe_filename = Path(file.filename or "evidence.bin").name.replace(" ", "_")
    case_upload_dir = settings.resolved_upload_dir / str(ctx.station_id) / str(case.id)
    case_upload_dir.mkdir(parents=True, exist_ok=True)
    dest_path = case_upload_dir / safe_filename

    content = await file.read()
    dest_path.write_bytes(content)

    is_media = ftype in {"CRIME_SCENE_IMAGE", "CCTV_VIDEO"}
    pages = [] if is_media else parse_document_pages(dest_path)
    full_text = "\n\n".join(p["text"] for p in pages) if pages else ""

    ev_file = EvidenceFile(
        station_id=ctx.station_id,
        case_id=case.id,
        filename=safe_filename,
        file_type=ftype,
        storage_path=str(dest_path),
        raw_text=full_text,
        page_count=max(1, len(pages)),
        uploaded_by_officer_id=ctx.officer_id,
    )
    db.add(ev_file)
    db.flush()

    if is_media:
        frames_dir = case_upload_dir / "frames"
        cctv_entries = process_cctv_or_image(
            file_path=dest_path,
            frames_dir=frames_dir,
            is_video=(ftype == "CCTV_VIDEO"),
        )
        rag_chunks = []
        frame_texts = []
        for entry in cctv_entries:
            log = CCTVAnalysisLog(
                station_id=ctx.station_id,
                case_id=case.id,
                evidence_file_id=ev_file.id,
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
            db.add(log)
            frame_desc = (
                f"CCTV/Scene log at {entry['timestamp_label']}: {entry['summary']} "
                f"Persons: {entry['persons_detected_json']}. Vehicles: {entry['vehicles_detected_json']}. "
                f"Clothing: {entry['clothing_notes']}. Anomalies: {entry['anomalies']}."
            )
            frame_texts.append(frame_desc)
            rag_chunks.append({"page_or_timestamp": entry["timestamp_label"], "text": frame_desc})

        ev_file.raw_text = "\n".join(frame_texts)
        rag_service.index_document_chunks(
            station_id=ctx.station_id,
            case_id=case.id,
            evidence_file_id=ev_file.id,
            filename=safe_filename,
            file_type=ftype,
            chunks=rag_chunks,
        )
    else:
        rag_service.index_document_chunks(
            station_id=ctx.station_id,
            case_id=case.id,
            evidence_file_id=ev_file.id,
            filename=safe_filename,
            file_type=ftype,
            chunks=pages,
        )
        extracted = extract_entities_from_pages(pages, safe_filename)
        for ent in extracted:
            db.add(
                ExtractedEntity(
                    station_id=ctx.station_id,
                    case_id=case.id,
                    evidence_file_id=ev_file.id,
                    entity_type=ent["entity_type"],
                    value=ent["value"],
                    normalized_value=ent["normalized_value"],
                    context_snippet=ent["context_snippet"],
                    source_ref=ent["source_ref"],
                )
            )

    db.commit()
    db.refresh(ev_file)

    # Refresh timeline automatically after new evidence ingestion
    all_files = db.query(EvidenceFile).filter(EvidenceFile.case_id == case.id, EvidenceFile.station_id == ctx.station_id).all()
    all_cctv = db.query(CCTVAnalysisLog).filter(CCTVAnalysisLog.case_id == case.id, CCTVAnalysisLog.station_id == ctx.station_id).all()
    tl_items = reconstruct_case_timeline(case, all_files, all_cctv)
    db.query(TimelineEvent).filter(TimelineEvent.case_id == case.id, TimelineEvent.station_id == ctx.station_id).delete()
    for item in tl_items:
        db.add(
            TimelineEvent(
                station_id=ctx.station_id,
                case_id=case.id,
                event_timestamp=item["event_timestamp"],
                display_time=item["display_time"],
                source_type=item["source_type"],
                source_ref=item["source_ref"],
                title=item["title"],
                description=item["description"],
                is_blind_spot=item["is_blind_spot"],
                gap_minutes=item["gap_minutes"],
            )
        )
    db.commit()

    record_audit_log(
        db,
        action="UPLOAD_EVIDENCE",
        status_val="SUCCESS",
        station_id=ctx.station_id,
        station_code=ctx.station_code,
        officer_id=ctx.officer_id,
        badge_id=ctx.badge_id,
        resource_type="EVIDENCE",
        resource_id=f"{case.case_number}/{safe_filename}",
        ip_address=request.client.host if request.client else None,
        details=f"Uploaded {ftype} ({safe_filename}) to case {case.case_number}",
    )

    return EvidenceFileResponse(
        id=ev_file.id,
        case_id=ev_file.case_id,
        filename=ev_file.filename,
        file_type=ev_file.file_type,
        page_count=ev_file.page_count,
        uploaded_at=ev_file.uploaded_at,
        raw_text_preview=(ev_file.raw_text or "")[:360],
    )


@router.get("/{case_id}/entities", response_model=List[ExtractedEntityResponse])
def list_case_entities(
    case_id: int,
    ctx: AuthenticatedContext = Depends(require_roles("STATION_SHO", "INVESTIGATING_OFFICER")),
    db: Session = Depends(get_db),
):
    case = get_authorized_case(db, ctx, case_id)
    return (
        db.query(ExtractedEntity)
        .filter(ExtractedEntity.case_id == case.id, ExtractedEntity.station_id == ctx.station_id)
        .order_by(ExtractedEntity.entity_type.asc(), ExtractedEntity.id.asc())
        .all()
    )


@router.get("/{case_id}/cctv-logs", response_model=List[CCTVLogResponse])
def list_cctv_logs(
    case_id: int,
    ctx: AuthenticatedContext = Depends(require_roles("STATION_SHO", "INVESTIGATING_OFFICER")),
    db: Session = Depends(get_db),
):
    case = get_authorized_case(db, ctx, case_id)
    logs = (
        db.query(CCTVAnalysisLog)
        .filter(CCTVAnalysisLog.case_id == case.id, CCTVAnalysisLog.station_id == ctx.station_id)
        .order_by(CCTVAnalysisLog.evidence_file_id.desc(), CCTVAnalysisLog.frame_number.asc())
        .all()
    )
    out: List[CCTVLogResponse] = []
    for log in logs:
        fname = Path(log.frame_image_path).name
        out.append(
            CCTVLogResponse(
                id=log.id,
                evidence_file_id=log.evidence_file_id,
                frame_number=log.frame_number,
                timestamp_sec=log.timestamp_sec,
                timestamp_label=log.timestamp_label,
                frame_url=f"/api/cases/{case.id}/frames/{fname}",
                objects_detected=json.loads(log.objects_detected or "[]"),
                persons_detected=json.loads(log.persons_detected or "[]"),
                vehicles_detected=json.loads(log.vehicles_detected or "[]"),
                clothing_notes=log.clothing_notes,
                anomalies=log.anomalies,
                summary=log.summary,
                confidence=log.confidence,
            )
        )
    return out


@router.get("/{case_id}/frames/{frame_filename}")
def get_secure_frame_image(
    case_id: int,
    frame_filename: str,
    token: Optional[str] = Query(None),
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
    db: Session = Depends(get_db),
):
    raw_token = credentials.credentials if credentials else token
    if not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")

    settings = get_settings()
    try:
        payload = jwt.decode(raw_token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token.")

    station = db.query(AuthorizedStation).filter(AuthorizedStation.id == payload.get("station_id")).first()
    officer = db.query(Officer).filter(Officer.id == payload.get("officer_id"), Officer.station_id == payload.get("station_id")).first()
    if not station or not station.is_active or not officer or not officer.is_active or officer.role == "SUPER_ADMIN":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized.")

    ctx = AuthenticatedContext(officer=officer, station=station, token_payload=payload)
    case = get_authorized_case(db, ctx, case_id, allow_cross_case_deny_audit=False)

    safe_name = Path(frame_filename).name
    frame_path = settings.resolved_upload_dir / str(ctx.station_id) / str(case.id) / "frames" / safe_name
    if not frame_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Frame not found.")
    return FileResponse(path=str(frame_path), media_type="image/jpeg")
