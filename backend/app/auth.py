from datetime import datetime, timedelta, timezone
from typing import Optional
import secrets
import string
import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import AuditLog, AuthorizedStation, Officer


security_scheme = HTTPBearer(auto_error=False)


def hash_secret(plain: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(plain.encode("utf-8"), salt).decode("utf-8")


def verify_secret(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def generate_station_access_key(prefix: str = "CL-KEY") -> str:
    alphabet = string.ascii_uppercase + string.digits
    part1 = "".join(secrets.choice(alphabet) for _ in range(4))
    part2 = "".join(secrets.choice(alphabet) for _ in range(4))
    part3 = "".join(secrets.choice(alphabet) for _ in range(4))
    return f"{prefix}-{part1}-{part2}-{part3}"


def create_access_token(officer: Officer, station: AuthorizedStation) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    payload = {
        "officer_id": officer.id,
        "badge_id": officer.badge_id,
        "role": officer.role,
        "station_id": station.id,
        "station_code": station.station_code,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def record_audit_log(
    db: Session,
    *,
    action: str,
    status_val: str,
    station_id: Optional[int] = None,
    station_code: Optional[str] = None,
    officer_id: Optional[int] = None,
    badge_id: Optional[str] = None,
    resource_type: Optional[str] = None,
    resource_id: Optional[str] = None,
    ip_address: Optional[str] = None,
    details: Optional[str] = None,
) -> None:
    entry = AuditLog(
        station_id=station_id,
        station_code=station_code,
        officer_id=officer_id,
        badge_id=badge_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        status=status_val,
        ip_address=ip_address,
        details=details,
    )
    db.add(entry)
    db.commit()


class AuthenticatedContext:
    def __init__(self, officer: Officer, station: AuthorizedStation, token_payload: dict):
        self.officer = officer
        self.station = station
        self.officer_id: int = officer.id
        self.badge_id: str = officer.badge_id
        self.role: str = officer.role
        # Strictly derived from verified JWT + DB station record
        self.station_id: int = station.id
        self.station_code: str = station.station_code
        self.token_payload = token_payload


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
    db: Session = Depends(get_db),
) -> AuthenticatedContext:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization token required.",
        )

    settings = get_settings()
    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Re-authenticate with station and officer credentials.",
        )
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        )

    officer_id = payload.get("officer_id")
    station_id = payload.get("station_id")
    if officer_id is None or station_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed token claims.",
        )

    station = db.query(AuthorizedStation).filter(AuthorizedStation.id == station_id).first()
    if not station or not station.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Station access revoked or unauthorized.",
        )

    officer = (
        db.query(Officer)
        .filter(Officer.id == officer_id, Officer.station_id == station.id)
        .first()
    )
    if not officer or not officer.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Officer account disabled or not found in authorized station.",
        )

    locked_until = _as_utc(officer.locked_until)
    if locked_until and locked_until > datetime.now(timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Officer account is temporarily locked due to failed login attempts.",
        )

    return AuthenticatedContext(officer=officer, station=station, token_payload=payload)


def require_roles(*allowed_roles: str):
    def _dependency(
        request: Request,
        ctx: AuthenticatedContext = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> AuthenticatedContext:
        if ctx.role not in allowed_roles:
            ip = request.client.host if request.client else None
            record_audit_log(
                db,
                action="RBAC_ACCESS_DENIED",
                status_val="DENIED",
                station_id=ctx.station_id,
                station_code=ctx.station_code,
                officer_id=ctx.officer_id,
                badge_id=ctx.badge_id,
                resource_type="ENDPOINT",
                resource_id=request.url.path,
                ip_address=ip,
                details=f"Role {ctx.role} denied; requires one of {allowed_roles}",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied for role {ctx.role}.",
            )
        return ctx

    return _dependency


def authenticate_two_layer(
    db: Session,
    *,
    station_code: str,
    station_access_key: str,
    badge_id: str,
    password: str,
    ip_address: Optional[str] = None,
) -> tuple[Officer, AuthorizedStation]:
    settings = get_settings()
    norm_station = station_code.strip().upper()
    norm_badge = badge_id.strip().upper()

    station = (
        db.query(AuthorizedStation)
        .filter(AuthorizedStation.station_code == norm_station)
        .first()
    )
    if not station:
        record_audit_log(
            db,
            action="LOGIN_ATTEMPT",
            status_val="DENIED",
            station_code=norm_station,
            badge_id=norm_badge,
            ip_address=ip_address,
            details="Unknown or unauthorized station code.",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid station authorization or officer credentials.",
        )

    if not station.is_active:
        record_audit_log(
            db,
            action="LOGIN_ATTEMPT",
            status_val="DENIED",
            station_id=station.id,
            station_code=station.station_code,
            badge_id=norm_badge,
            ip_address=ip_address,
            details="Station has been deactivated/revoked by Department HQ.",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Police station authorization has been revoked.",
        )

    if not verify_secret(station_access_key.strip(), station.station_access_key_hash):
        record_audit_log(
            db,
            action="LOGIN_ATTEMPT",
            status_val="DENIED",
            station_id=station.id,
            station_code=station.station_code,
            badge_id=norm_badge,
            ip_address=ip_address,
            details="Invalid station access key.",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid station authorization or officer credentials.",
        )

    officer = (
        db.query(Officer)
        .filter(Officer.station_id == station.id, Officer.badge_id == norm_badge)
        .first()
    )
    if not officer:
        record_audit_log(
            db,
            action="LOGIN_ATTEMPT",
            status_val="DENIED",
            station_id=station.id,
            station_code=station.station_code,
            badge_id=norm_badge,
            ip_address=ip_address,
            details="Badge ID not registered at this authorized station.",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid station authorization or officer credentials.",
        )

    now = datetime.now(timezone.utc)
    locked_until = _as_utc(officer.locked_until)
    if locked_until and locked_until > now:
        remaining_mins = max(1, int((locked_until - now).total_seconds() // 60) + 1)
        record_audit_log(
            db,
            action="LOGIN_ATTEMPT",
            status_val="LOCKED",
            station_id=station.id,
            station_code=station.station_code,
            officer_id=officer.id,
            badge_id=officer.badge_id,
            ip_address=ip_address,
            details=f"Account locked; {remaining_mins} minute(s) remaining.",
        )
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail=f"Account locked due to 5 failed attempts. Try again in {remaining_mins} minute(s).",
        )

    if not officer.is_active:
        record_audit_log(
            db,
            action="LOGIN_ATTEMPT",
            status_val="DENIED",
            station_id=station.id,
            station_code=station.station_code,
            officer_id=officer.id,
            badge_id=officer.badge_id,
            ip_address=ip_address,
            details="Officer account is deactivated.",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Officer account is deactivated. Contact your Station SHO.",
        )

    if not verify_secret(password, officer.password_hash):
        officer.failed_attempts += 1
        status_val = "DENIED"
        detail_msg = f"Invalid officer password (attempt {officer.failed_attempts}/{settings.MAX_LOGIN_ATTEMPTS})."
        if officer.failed_attempts >= settings.MAX_LOGIN_ATTEMPTS:
            officer.locked_until = now + timedelta(minutes=settings.LOCKOUT_MINUTES)
            status_val = "LOCKED"
            detail_msg = f"Account locked for {settings.LOCKOUT_MINUTES} minutes after {officer.failed_attempts} failed attempts."
        db.commit()
        record_audit_log(
            db,
            action="LOGIN_ATTEMPT",
            status_val=status_val,
            station_id=station.id,
            station_code=station.station_code,
            officer_id=officer.id,
            badge_id=officer.badge_id,
            ip_address=ip_address,
            details=detail_msg,
        )
        if status_val == "LOCKED":
            raise HTTPException(
                status_code=status.HTTP_423_LOCKED,
                detail=f"Account locked for {settings.LOCKOUT_MINUTES} minutes after 5 failed login attempts.",
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid station authorization or officer credentials.",
        )

    # Successful login: reset failed attempts & lockout
    officer.failed_attempts = 0
    officer.locked_until = None
    db.commit()
    record_audit_log(
        db,
        action="LOGIN_SUCCESS",
        status_val="SUCCESS",
        station_id=station.id,
        station_code=station.station_code,
        officer_id=officer.id,
        badge_id=officer.badge_id,
        ip_address=ip_address,
        details=f"Officer {officer.badge_id} ({officer.role}) authenticated.",
    )
    return officer, station
