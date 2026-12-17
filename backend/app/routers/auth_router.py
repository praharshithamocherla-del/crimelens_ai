from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.auth import (
    AuthenticatedContext,
    authenticate_two_layer,
    create_access_token,
    get_current_user,
)
from app.config import get_settings
from app.database import get_db
from app.schemas import LoginRequest, LoginResponse, OfficerInfo, SystemStatusResponse


router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.get("/system-status", response_model=SystemStatusResponse)
def get_system_status():
    settings = get_settings()
    live = settings.is_live_gemini
    return SystemStatusResponse(
        ai_mode="LIVE" if live else "DEMO",
        ai_banner="Live Gemini API Active" if live else "Demo Mode (Add GEMINI_API_KEY to .env)",
        gemini_model=settings.GEMINI_MODEL,
    )


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else None
    officer, station = authenticate_two_layer(
        db,
        station_code=payload.station_code,
        station_access_key=payload.station_access_key,
        badge_id=payload.badge_id,
        password=payload.password,
        ip_address=ip,
    )
    settings = get_settings()
    token = create_access_token(officer, station)
    return LoginResponse(
        access_token=token,
        expires_in_minutes=settings.JWT_EXPIRE_MINUTES,
        officer=OfficerInfo(
            id=officer.id,
            station_id=station.id,
            station_code=station.station_code,
            station_name=station.station_name,
            district=station.district,
            badge_id=officer.badge_id,
            full_name=officer.full_name,
            rank=officer.rank,
            role=officer.role,
        ),
    )


@router.get("/me", response_model=OfficerInfo)
def get_me(ctx: AuthenticatedContext = Depends(get_current_user)):
    return OfficerInfo(
        id=ctx.officer.id,
        station_id=ctx.station.id,
        station_code=ctx.station.station_code,
        station_name=ctx.station.station_name,
        district=ctx.station.district,
        badge_id=ctx.officer.badge_id,
        full_name=ctx.officer.full_name,
        rank=ctx.officer.rank,
        role=ctx.officer.role,
    )
