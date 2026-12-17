from typing import List
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.auth import AuthenticatedContext, record_audit_log, require_roles
from app.database import get_db
from app.models import EvidenceFile, WitnessInconsistency
from app.routers.cases_router import get_authorized_case
from app.schemas import (
    ChatQueryRequest,
    ChatQueryResponse,
    InconsistencyVerifyRequest,
    WitnessInconsistencyResponse,
)
from app.services.inconsistency_service import detect_witness_inconsistencies
from app.services.rag_service import rag_service


router = APIRouter(prefix="/api/cases", tags=["Witness Analysis & Guarded RAG Chatbot"])


@router.get("/{case_id}/inconsistencies", response_model=List[WitnessInconsistencyResponse])
def list_inconsistencies(
    case_id: int,
    ctx: AuthenticatedContext = Depends(require_roles("STATION_SHO", "INVESTIGATING_OFFICER")),
    db: Session = Depends(get_db),
):
    case = get_authorized_case(db, ctx, case_id)
    return (
        db.query(WitnessInconsistency)
        .filter(WitnessInconsistency.case_id == case.id, WitnessInconsistency.station_id == ctx.station_id)
        .order_by(WitnessInconsistency.id.asc())
        .all()
    )


@router.post("/{case_id}/inconsistencies/analyze", response_model=List[WitnessInconsistencyResponse])
def run_inconsistency_analysis(
    case_id: int,
    request: Request,
    ctx: AuthenticatedContext = Depends(require_roles("STATION_SHO", "INVESTIGATING_OFFICER")),
    db: Session = Depends(get_db),
):
    case = get_authorized_case(db, ctx, case_id)
    witness_files = (
        db.query(EvidenceFile)
        .filter(
            EvidenceFile.case_id == case.id,
            EvidenceFile.station_id == ctx.station_id,
            EvidenceFile.file_type == "WITNESS_STATEMENT",
        )
        .order_by(EvidenceFile.id.asc())
        .all()
    )
    if len(witness_files) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least 2 witness statements are required to run inconsistency comparison.",
        )

    detected = detect_witness_inconsistencies(witness_files)
    db.query(WitnessInconsistency).filter(
        WitnessInconsistency.case_id == case.id,
        WitnessInconsistency.station_id == ctx.station_id,
    ).delete()

    created: List[WitnessInconsistency] = []
    for item in detected:
        row = WitnessInconsistency(
            station_id=ctx.station_id,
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
        db.add(row)
        created.append(row)
    db.commit()
    for row in created:
        db.refresh(row)

    record_audit_log(
        db,
        action="ANALYZE_INCONSISTENCIES",
        status_val="SUCCESS",
        station_id=ctx.station_id,
        station_code=ctx.station_code,
        officer_id=ctx.officer_id,
        badge_id=ctx.badge_id,
        resource_type="CASE",
        resource_id=case.case_number,
        ip_address=request.client.host if request.client else None,
        details=f"Detected {len(created)} witness inconsistencies",
    )
    return created


@router.patch("/{case_id}/inconsistencies/{inc_id}/verify", response_model=WitnessInconsistencyResponse)
def verify_inconsistency(
    case_id: int,
    inc_id: int,
    payload: InconsistencyVerifyRequest,
    ctx: AuthenticatedContext = Depends(require_roles("STATION_SHO", "INVESTIGATING_OFFICER")),
    db: Session = Depends(get_db),
):
    case = get_authorized_case(db, ctx, case_id)
    row = (
        db.query(WitnessInconsistency)
        .filter(
            WitnessInconsistency.id == inc_id,
            WitnessInconsistency.case_id == case.id,
            WitnessInconsistency.station_id == ctx.station_id,
        )
        .first()
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inconsistency record not found.")

    row.is_verified_by_io = payload.is_verified_by_io
    row.verified_by_officer_id = ctx.officer_id if payload.is_verified_by_io else None
    db.commit()
    db.refresh(row)
    return row


@router.post("/{case_id}/chat", response_model=ChatQueryResponse)
def guarded_rag_chatbot(
    case_id: int,
    payload: ChatQueryRequest,
    request: Request,
    ctx: AuthenticatedContext = Depends(require_roles("STATION_SHO", "INVESTIGATING_OFFICER")),
    db: Session = Depends(get_db),
):
    case = get_authorized_case(db, ctx, case_id)
    result = rag_service.answer_case_query(
        station_id=ctx.station_id,
        station_code=ctx.station_code,
        case_id=case.id,
        query=payload.query,
    )

    audit_status = "SUCCESS" if result["status"] == "VERIFIED" else "DENIED"
    record_audit_log(
        db,
        action="RAG_CHAT_QUERY",
        status_val=audit_status,
        station_id=ctx.station_id,
        station_code=ctx.station_code,
        officer_id=ctx.officer_id,
        badge_id=ctx.badge_id,
        resource_type="CASE",
        resource_id=case.case_number,
        ip_address=request.client.host if request.client else None,
        details=f"status={result['status']} layer={result.get('guardrail_layer_triggered') or 'NONE'}",
    )
    return ChatQueryResponse(**result)
