from datetime import datetime, timezone
from typing import List
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import Response
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth import AuthenticatedContext, record_audit_log, require_roles
from app.database import get_db
from app.models import (
    CCTVAnalysisLog,
    Case,
    EvidenceFile,
    ExtractedEntity,
    Officer,
    TimelineEvent,
    WitnessInconsistency,
)
from app.schemas import (
    CaseAssignRequest,
    CaseCreateRequest,
    CaseGraphResponse,
    CaseResponse,
    SimilarCaseMatch,
    TimelineEventResponse,
)
from app.services.graph_service import build_case_evidence_graph
from app.services.report_service import generate_case_investigation_pdf
from app.services.similarity_service import find_similar_historical_cases
from app.services.timeline_service import reconstruct_case_timeline


router = APIRouter(prefix="/api/cases", tags=["Cases & Investigation"])


def get_authorized_case(
    db: Session,
    ctx: AuthenticatedContext,
    case_id: int,
    *,
    allow_cross_case_deny_audit: bool = True,
) -> Case:
    case = (
        db.query(Case)
        .filter(Case.id == case_id, Case.station_id == ctx.station_id)
        .first()
    )
    if not case:
        if allow_cross_case_deny_audit:
            record_audit_log(
                db,
                action="TENANT_ISOLATION_BLOCK",
                status_val="DENIED",
                station_id=ctx.station_id,
                station_code=ctx.station_code,
                officer_id=ctx.officer_id,
                badge_id=ctx.badge_id,
                resource_type="CASE",
                resource_id=str(case_id),
                details=f"Case {case_id} does not belong to station {ctx.station_code}",
            )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Case not found in your authorized police station.",
        )

    if ctx.role == "INVESTIGATING_OFFICER" and case.assigned_officer_id != ctx.officer_id:
        record_audit_log(
            db,
            action="CASE_ASSIGNMENT_BLOCK",
            status_val="DENIED",
            station_id=ctx.station_id,
            station_code=ctx.station_code,
            officer_id=ctx.officer_id,
            badge_id=ctx.badge_id,
            resource_type="CASE",
            resource_id=case.case_number,
            details=f"IO {ctx.badge_id} attempted to access unassigned case {case.case_number}",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Case is not assigned to your badge ID.",
        )
    return case


def _serialize_case(db: Session, case: Case) -> CaseResponse:
    assigned = db.query(Officer).filter(Officer.id == case.assigned_officer_id).first() if case.assigned_officer_id else None
    ev_cnt = db.query(func.count(EvidenceFile.id)).filter(EvidenceFile.case_id == case.id).scalar() or 0
    ent_cnt = db.query(func.count(ExtractedEntity.id)).filter(ExtractedEntity.case_id == case.id).scalar() or 0
    inc_cnt = db.query(func.count(WitnessInconsistency.id)).filter(WitnessInconsistency.case_id == case.id).scalar() or 0
    return CaseResponse(
        id=case.id,
        station_id=case.station_id,
        case_number=case.case_number,
        title=case.title,
        crime_type=case.crime_type,
        modus_operandi=case.modus_operandi,
        weapon_used=case.weapon_used,
        location=case.location,
        incident_date=case.incident_date,
        status=case.status,
        is_historical_unsolved=case.is_historical_unsolved,
        assigned_officer_id=case.assigned_officer_id,
        assigned_officer_name=assigned.full_name if assigned else None,
        assigned_officer_badge=assigned.badge_id if assigned else None,
        approved_by_sho_id=case.approved_by_sho_id,
        approved_at=case.approved_at,
        summary=case.summary,
        created_at=case.created_at,
        evidence_count=ev_cnt,
        entity_count=ent_cnt,
        inconsistency_count=inc_cnt,
    )


@router.get("", response_model=List[CaseResponse])
def list_station_cases(
    ctx: AuthenticatedContext = Depends(require_roles("STATION_SHO", "INVESTIGATING_OFFICER")),
    db: Session = Depends(get_db),
):
    q = db.query(Case).filter(Case.station_id == ctx.station_id)
    if ctx.role == "INVESTIGATING_OFFICER":
        q = q.filter(Case.assigned_officer_id == ctx.officer_id)
    cases = q.order_by(Case.id.desc()).all()
    return [_serialize_case(db, c) for c in cases]


@router.post("", response_model=CaseResponse, status_code=status.HTTP_201_CREATED)
def create_case(
    payload: CaseCreateRequest,
    request: Request,
    ctx: AuthenticatedContext = Depends(require_roles("STATION_SHO", "INVESTIGATING_OFFICER")),
    db: Session = Depends(get_db),
):
    norm_num = payload.case_number.strip().upper()
    existing = (
        db.query(Case)
        .filter(Case.station_id == ctx.station_id, Case.case_number == norm_num)
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Case {norm_num} already exists in station {ctx.station_code}.",
        )

    assigned_id = payload.assigned_officer_id
    if ctx.role == "INVESTIGATING_OFFICER":
        assigned_id = ctx.officer_id
    elif assigned_id is not None:
        target_officer = (
            db.query(Officer)
            .filter(Officer.id == assigned_id, Officer.station_id == ctx.station_id)
            .first()
        )
        if not target_officer:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Assigned officer must belong to your authorized station.",
            )

    case = Case(
        station_id=ctx.station_id,
        case_number=norm_num,
        title=payload.title.strip(),
        crime_type=payload.crime_type.strip(),
        modus_operandi=payload.modus_operandi.strip(),
        weapon_used=payload.weapon_used.strip() if payload.weapon_used else None,
        location=payload.location.strip(),
        incident_date=payload.incident_date.strip(),
        status="OPEN",
        is_historical_unsolved=False,
        assigned_officer_id=assigned_id,
        summary=payload.summary.strip() if payload.summary else None,
    )
    db.add(case)
    db.commit()
    db.refresh(case)

    record_audit_log(
        db,
        action="CREATE_CASE",
        status_val="SUCCESS",
        station_id=ctx.station_id,
        station_code=ctx.station_code,
        officer_id=ctx.officer_id,
        badge_id=ctx.badge_id,
        resource_type="CASE",
        resource_id=case.case_number,
        ip_address=request.client.host if request.client else None,
        details=f"Created case {case.case_number}",
    )
    return _serialize_case(db, case)


@router.get("/{case_id}", response_model=CaseResponse)
def get_case(
    case_id: int,
    ctx: AuthenticatedContext = Depends(require_roles("STATION_SHO", "INVESTIGATING_OFFICER")),
    db: Session = Depends(get_db),
):
    case = get_authorized_case(db, ctx, case_id)
    return _serialize_case(db, case)


@router.post("/{case_id}/assign", response_model=CaseResponse)
def assign_case_to_officer(
    case_id: int,
    payload: CaseAssignRequest,
    request: Request,
    ctx: AuthenticatedContext = Depends(require_roles("STATION_SHO")),
    db: Session = Depends(get_db),
):
    case = get_authorized_case(db, ctx, case_id)
    target = (
        db.query(Officer)
        .filter(Officer.id == payload.assigned_officer_id, Officer.station_id == ctx.station_id, Officer.is_active == True)  # noqa: E712
        .first()
    )
    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active officer not found in your station.",
        )

    case.assigned_officer_id = target.id
    db.commit()
    db.refresh(case)

    record_audit_log(
        db,
        action="ASSIGN_CASE",
        status_val="SUCCESS",
        station_id=ctx.station_id,
        station_code=ctx.station_code,
        officer_id=ctx.officer_id,
        badge_id=ctx.badge_id,
        resource_type="CASE",
        resource_id=case.case_number,
        ip_address=request.client.host if request.client else None,
        details=f"Assigned case {case.case_number} to {target.badge_id}",
    )
    return _serialize_case(db, case)


@router.post("/{case_id}/approve", response_model=CaseResponse)
def approve_and_lock_case(
    case_id: int,
    request: Request,
    ctx: AuthenticatedContext = Depends(require_roles("STATION_SHO")),
    db: Session = Depends(get_db),
):
    case = get_authorized_case(db, ctx, case_id)
    case.status = "LOCKED_APPROVED"
    case.approved_by_sho_id = ctx.officer_id
    case.approved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(case)

    record_audit_log(
        db,
        action="APPROVE_LOCK_CASE",
        status_val="SUCCESS",
        station_id=ctx.station_id,
        station_code=ctx.station_code,
        officer_id=ctx.officer_id,
        badge_id=ctx.badge_id,
        resource_type="CASE",
        resource_id=case.case_number,
        ip_address=request.client.host if request.client else None,
        details=f"SHO {ctx.badge_id} approved and locked final investigation dossier",
    )
    return _serialize_case(db, case)


@router.get("/{case_id}/similarity", response_model=List[SimilarCaseMatch])
def get_historical_similarity(
    case_id: int,
    ctx: AuthenticatedContext = Depends(require_roles("STATION_SHO", "INVESTIGATING_OFFICER")),
    db: Session = Depends(get_db),
):
    case = get_authorized_case(db, ctx, case_id)
    return find_similar_historical_cases(db, target_case=case, limit=5)


@router.get("/{case_id}/timeline", response_model=List[TimelineEventResponse])
def get_case_timeline(
    case_id: int,
    ctx: AuthenticatedContext = Depends(require_roles("STATION_SHO", "INVESTIGATING_OFFICER")),
    db: Session = Depends(get_db),
):
    case = get_authorized_case(db, ctx, case_id)
    events = (
        db.query(TimelineEvent)
        .filter(TimelineEvent.case_id == case.id, TimelineEvent.station_id == ctx.station_id)
        .order_by(TimelineEvent.event_timestamp.asc(), TimelineEvent.id.asc())
        .all()
    )
    if not events:
        return rebuild_timeline(case_id, ctx, db)
    return events


@router.post("/{case_id}/timeline/reconstruct", response_model=List[TimelineEventResponse])
def rebuild_timeline(
    case_id: int,
    ctx: AuthenticatedContext = Depends(require_roles("STATION_SHO", "INVESTIGATING_OFFICER")),
    db: Session = Depends(get_db),
):
    case = get_authorized_case(db, ctx, case_id)
    ev_files = (
        db.query(EvidenceFile)
        .filter(EvidenceFile.case_id == case.id, EvidenceFile.station_id == ctx.station_id)
        .all()
    )
    cctv_logs = (
        db.query(CCTVAnalysisLog)
        .filter(CCTVAnalysisLog.case_id == case.id, CCTVAnalysisLog.station_id == ctx.station_id)
        .all()
    )
    reconstructed = reconstruct_case_timeline(case, ev_files, cctv_logs)

    db.query(TimelineEvent).filter(
        TimelineEvent.case_id == case.id,
        TimelineEvent.station_id == ctx.station_id,
    ).delete()

    created: List[TimelineEvent] = []
    for item in reconstructed:
        ev = TimelineEvent(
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
        db.add(ev)
        created.append(ev)
    db.commit()
    for ev in created:
        db.refresh(ev)
    return created


@router.get("/{case_id}/graph", response_model=CaseGraphResponse)
def get_case_evidence_graph(
    case_id: int,
    ctx: AuthenticatedContext = Depends(require_roles("STATION_SHO", "INVESTIGATING_OFFICER")),
    db: Session = Depends(get_db),
):
    case = get_authorized_case(db, ctx, case_id)
    ev_files = (
        db.query(EvidenceFile)
        .filter(EvidenceFile.case_id == case.id, EvidenceFile.station_id == ctx.station_id)
        .all()
    )
    entities = (
        db.query(ExtractedEntity)
        .filter(ExtractedEntity.case_id == case.id, ExtractedEntity.station_id == ctx.station_id)
        .all()
    )
    return build_case_evidence_graph(case, ev_files, entities)


@router.get("/{case_id}/report/pdf")
def export_case_pdf_report(
    case_id: int,
    request: Request,
    ctx: AuthenticatedContext = Depends(require_roles("STATION_SHO", "INVESTIGATING_OFFICER")),
    db: Session = Depends(get_db),
):
    case = get_authorized_case(db, ctx, case_id)
    assigned = db.query(Officer).filter(Officer.id == case.assigned_officer_id).first() if case.assigned_officer_id else None
    sho = db.query(Officer).filter(Officer.id == case.approved_by_sho_id).first() if case.approved_by_sho_id else None
    timeline = (
        db.query(TimelineEvent)
        .filter(TimelineEvent.case_id == case.id, TimelineEvent.station_id == ctx.station_id)
        .order_by(TimelineEvent.event_timestamp.asc())
        .all()
    )
    inconsistencies = (
        db.query(WitnessInconsistency)
        .filter(WitnessInconsistency.case_id == case.id, WitnessInconsistency.station_id == ctx.station_id)
        .all()
    )
    ev_files = (
        db.query(EvidenceFile)
        .filter(EvidenceFile.case_id == case.id, EvidenceFile.station_id == ctx.station_id)
        .all()
    )
    entities = (
        db.query(ExtractedEntity)
        .filter(ExtractedEntity.case_id == case.id, ExtractedEntity.station_id == ctx.station_id)
        .all()
    )
    graph = build_case_evidence_graph(case, ev_files, entities)
    similar = find_similar_historical_cases(db, target_case=case, limit=5)

    pdf_bytes = generate_case_investigation_pdf(
        station=ctx.station,
        case=case,
        assigned_officer=assigned,
        approved_sho=sho,
        timeline=timeline,
        inconsistencies=inconsistencies,
        entities=entities,
        graph_stats=graph["stats"],
        similar_cases=similar,
    )

    record_audit_log(
        db,
        action="EXPORT_PDF_REPORT",
        status_val="SUCCESS",
        station_id=ctx.station_id,
        station_code=ctx.station_code,
        officer_id=ctx.officer_id,
        badge_id=ctx.badge_id,
        resource_type="CASE",
        resource_id=case.case_number,
        ip_address=request.client.host if request.client else None,
        details=f"Generated official investigation PDF for {case.case_number}",
    )

    safe_name = case.case_number.replace("/", "_")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="CrimeLens_Report_{safe_name}.pdf"'},
    )
