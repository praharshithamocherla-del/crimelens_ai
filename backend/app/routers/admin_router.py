from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth import (
    AuthenticatedContext,
    generate_station_access_key,
    hash_secret,
    record_audit_log,
    require_roles,
)
from app.database import get_db
from app.models import AuditLog, AuthorizedStation, Case, Officer
from app.schemas import (
    AuditLogResponse,
    StationCreateRequest,
    StationCreateResponse,
    StationKeyResetResponse,
    StationResponse,
)


router = APIRouter(prefix="/api/admin", tags=["Super Admin HQ"])


def _to_station_response(db: Session, st: AuthorizedStation) -> StationResponse:
    officer_count = db.query(func.count(Officer.id)).filter(Officer.station_id == st.id).scalar() or 0
    case_count = db.query(func.count(Case.id)).filter(Case.station_id == st.id).scalar() or 0
    return StationResponse(
        id=st.id,
        station_code=st.station_code,
        station_name=st.station_name,
        district=st.district,
        is_active=st.is_active,
        created_at=st.created_at,
        revoked_at=st.revoked_at,
        officer_count=officer_count,
        case_count=case_count,
    )


@router.get("/stations", response_model=List[StationResponse])
def list_stations(
    ctx: AuthenticatedContext = Depends(require_roles("SUPER_ADMIN")),
    db: Session = Depends(get_db),
):
    stations = db.query(AuthorizedStation).order_by(AuthorizedStation.id.asc()).all()
    return [_to_station_response(db, st) for st in stations]


@router.post("/stations", response_model=StationCreateResponse, status_code=status.HTTP_201_CREATED)
def authorize_station(
    payload: StationCreateRequest,
    request: Request,
    ctx: AuthenticatedContext = Depends(require_roles("SUPER_ADMIN")),
    db: Session = Depends(get_db),
):
    norm_code = payload.station_code.strip().upper()
    existing = db.query(AuthorizedStation).filter(AuthorizedStation.station_code == norm_code).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Station code {norm_code} is already registered.",
        )

    raw_key = generate_station_access_key()
    station = AuthorizedStation(
        station_code=norm_code,
        station_name=payload.station_name.strip(),
        district=payload.district.strip(),
        is_active=True,
        station_access_key_hash=hash_secret(raw_key),
    )
    db.add(station)
    db.flush()

    created_sho_badge: Optional[str] = None
    if payload.sho_badge_id and payload.sho_full_name and payload.sho_password:
        created_sho_badge = payload.sho_badge_id.strip().upper()
        sho = Officer(
            station_id=station.id,
            badge_id=created_sho_badge,
            full_name=payload.sho_full_name.strip(),
            rank="Inspector (SHO)",
            role="STATION_SHO",
            password_hash=hash_secret(payload.sho_password),
            is_active=True,
        )
        db.add(sho)

    db.commit()
    db.refresh(station)

    record_audit_log(
        db,
        action="AUTHORIZE_STATION",
        status_val="SUCCESS",
        station_id=ctx.station_id,
        station_code=ctx.station_code,
        officer_id=ctx.officer_id,
        badge_id=ctx.badge_id,
        resource_type="STATION",
        resource_id=station.station_code,
        ip_address=request.client.host if request.client else None,
        details=f"Authorized station {station.station_code} ({station.district})",
    )

    return StationCreateResponse(
        station=_to_station_response(db, station),
        generated_station_access_key=raw_key,
        sho_created_badge_id=created_sho_badge,
    )


@router.post("/stations/{station_id}/toggle", response_model=StationResponse)
def toggle_station_status(
    station_id: int,
    request: Request,
    ctx: AuthenticatedContext = Depends(require_roles("SUPER_ADMIN")),
    db: Session = Depends(get_db),
):
    station = db.query(AuthorizedStation).filter(AuthorizedStation.id == station_id).first()
    if not station:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Station not found.")
    if station.id == ctx.station_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot revoke Department HQ station.",
        )

    station.is_active = not station.is_active
    station.revoked_at = None if station.is_active else datetime.now(timezone.utc)
    db.commit()
    db.refresh(station)

    action_name = "ACTIVATE_STATION" if station.is_active else "REVOKE_STATION"
    record_audit_log(
        db,
        action=action_name,
        status_val="SUCCESS",
        station_id=ctx.station_id,
        station_code=ctx.station_code,
        officer_id=ctx.officer_id,
        badge_id=ctx.badge_id,
        resource_type="STATION",
        resource_id=station.station_code,
        ip_address=request.client.host if request.client else None,
        details=f"Station {station.station_code} active={station.is_active}",
    )
    return _to_station_response(db, station)


@router.post("/stations/{station_id}/reset-key", response_model=StationKeyResetResponse)
def reset_station_access_key(
    station_id: int,
    request: Request,
    ctx: AuthenticatedContext = Depends(require_roles("SUPER_ADMIN")),
    db: Session = Depends(get_db),
):
    station = db.query(AuthorizedStation).filter(AuthorizedStation.id == station_id).first()
    if not station:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Station not found.")
    new_key = generate_station_access_key()
    station.station_access_key_hash = hash_secret(new_key)
    db.commit()

    record_audit_log(
        db,
        action="ROTATE_STATION_KEY",
        status_val="SUCCESS",
        station_id=ctx.station_id,
        station_code=ctx.station_code,
        officer_id=ctx.officer_id,
        badge_id=ctx.badge_id,
        resource_type="STATION",
        resource_id=station.station_code,
        ip_address=request.client.host if request.client else None,
        details=f"Rotated access key for {station.station_code}",
    )
    return StationKeyResetResponse(station_code=station.station_code, new_station_access_key=new_key)


@router.get("/audit-logs", response_model=List[AuditLogResponse])
def get_global_audit_logs(
    station_code: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None),
    limit: int = Query(150, ge=1, le=500),
    ctx: AuthenticatedContext = Depends(require_roles("SUPER_ADMIN")),
    db: Session = Depends(get_db),
):
    q = db.query(AuditLog)
    if station_code:
        q = q.filter(AuditLog.station_code == station_code.strip().upper())
    if status_filter:
        q = q.filter(AuditLog.status == status_filter.strip().upper())
    return q.order_by(AuditLog.id.desc()).limit(limit).all()
