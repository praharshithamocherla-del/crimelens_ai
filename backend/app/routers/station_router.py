from typing import List
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.auth import (
    AuthenticatedContext,
    hash_secret,
    record_audit_log,
    require_roles,
)
from app.database import get_db
from app.models import Officer
from app.schemas import OfficerCreateRequest, OfficerResponse


router = APIRouter(prefix="/api/station", tags=["Station SHO Management"])


@router.get("/officers", response_model=List[OfficerResponse])
def list_station_officers(
    ctx: AuthenticatedContext = Depends(require_roles("STATION_SHO")),
    db: Session = Depends(get_db),
):
    # Strictly scoped to ctx.station_id from verified JWT
    return (
        db.query(Officer)
        .filter(Officer.station_id == ctx.station_id)
        .order_by(Officer.id.asc())
        .all()
    )


@router.post("/officers", response_model=OfficerResponse, status_code=status.HTTP_201_CREATED)
def register_station_officer(
    payload: OfficerCreateRequest,
    request: Request,
    ctx: AuthenticatedContext = Depends(require_roles("STATION_SHO")),
    db: Session = Depends(get_db),
):
    if payload.role not in {"INVESTIGATING_OFFICER", "STATION_SHO"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="SHO may only create INVESTIGATING_OFFICER or STATION_SHO accounts.",
        )

    norm_badge = payload.badge_id.strip().upper()
    existing = (
        db.query(Officer)
        .filter(Officer.station_id == ctx.station_id, Officer.badge_id == norm_badge)
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Badge {norm_badge} already exists in station {ctx.station_code}.",
        )

    officer = Officer(
        station_id=ctx.station_id,
        badge_id=norm_badge,
        full_name=payload.full_name.strip(),
        rank=payload.rank.strip(),
        role=payload.role,
        password_hash=hash_secret(payload.password),
        is_active=True,
    )
    db.add(officer)
    db.commit()
    db.refresh(officer)

    record_audit_log(
        db,
        action="REGISTER_OFFICER",
        status_val="SUCCESS",
        station_id=ctx.station_id,
        station_code=ctx.station_code,
        officer_id=ctx.officer_id,
        badge_id=ctx.badge_id,
        resource_type="OFFICER",
        resource_id=officer.badge_id,
        ip_address=request.client.host if request.client else None,
        details=f"Registered officer {officer.badge_id} ({officer.role}) in {ctx.station_code}",
    )
    return officer


@router.post("/officers/{officer_id}/toggle", response_model=OfficerResponse)
def toggle_or_unlock_officer(
    officer_id: int,
    request: Request,
    ctx: AuthenticatedContext = Depends(require_roles("STATION_SHO")),
    db: Session = Depends(get_db),
):
    officer = (
        db.query(Officer)
        .filter(Officer.id == officer_id, Officer.station_id == ctx.station_id)
        .first()
    )
    if not officer:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Officer not found in your station.")
    if officer.id == ctx.officer_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot deactivate your own account.")

    # If locked, unlock first; otherwise toggle active state
    if officer.locked_until is not None or officer.failed_attempts > 0:
        officer.locked_until = None
        officer.failed_attempts = 0
        officer.is_active = True
        action_detail = f"Unlocked officer {officer.badge_id}"
    else:
        officer.is_active = not officer.is_active
        action_detail = f"Set officer {officer.badge_id} active={officer.is_active}"

    db.commit()
    db.refresh(officer)

    record_audit_log(
        db,
        action="MANAGE_OFFICER",
        status_val="SUCCESS",
        station_id=ctx.station_id,
        station_code=ctx.station_code,
        officer_id=ctx.officer_id,
        badge_id=ctx.badge_id,
        resource_type="OFFICER",
        resource_id=officer.badge_id,
        ip_address=request.client.host if request.client else None,
        details=action_detail,
    )
    return officer
