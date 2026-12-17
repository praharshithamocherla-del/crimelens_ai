from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AuthorizedStation(Base):
    __tablename__ = "authorized_stations"

    id = Column(Integer, primary_key=True, index=True)
    station_code = Column(String(64), unique=True, nullable=False, index=True)
    station_name = Column(String(200), nullable=False)
    district = Column(String(120), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    station_access_key_hash = Column(String(255), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)

    officers = relationship("Officer", back_populates="station", cascade="all, delete-orphan")
    cases = relationship("Case", back_populates="station", cascade="all, delete-orphan")


class Officer(Base):
    __tablename__ = "officers"
    __table_args__ = (
        UniqueConstraint("station_id", "badge_id", name="uq_station_badge"),
    )

    id = Column(Integer, primary_key=True, index=True)
    station_id = Column(Integer, ForeignKey("authorized_stations.id", ondelete="CASCADE"), nullable=False, index=True)
    badge_id = Column(String(64), nullable=False, index=True)
    full_name = Column(String(150), nullable=False)
    rank = Column(String(100), nullable=False)
    role = Column(String(32), nullable=False)  # SUPER_ADMIN, STATION_SHO, INVESTIGATING_OFFICER
    password_hash = Column(String(255), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    failed_attempts = Column(Integer, default=0, nullable=False)
    locked_until = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    station = relationship("AuthorizedStation", back_populates="officers")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    station_id = Column(Integer, nullable=True, index=True)
    station_code = Column(String(64), nullable=True, index=True)
    officer_id = Column(Integer, nullable=True, index=True)
    badge_id = Column(String(64), nullable=True, index=True)
    action = Column(String(120), nullable=False, index=True)
    resource_type = Column(String(64), nullable=True)
    resource_id = Column(String(64), nullable=True)
    status = Column(String(32), nullable=False)  # SUCCESS, DENIED, LOCKED, ERROR
    ip_address = Column(String(64), nullable=True)
    details = Column(Text, nullable=True)


class Case(Base):
    __tablename__ = "cases"
    __table_args__ = (
        UniqueConstraint("station_id", "case_number", name="uq_station_case_number"),
    )

    id = Column(Integer, primary_key=True, index=True)
    station_id = Column(Integer, ForeignKey("authorized_stations.id", ondelete="CASCADE"), nullable=False, index=True)
    case_number = Column(String(64), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    crime_type = Column(String(100), nullable=False)
    modus_operandi = Column(Text, nullable=False)
    weapon_used = Column(String(120), nullable=True)
    location = Column(String(255), nullable=False)
    incident_date = Column(String(64), nullable=False)
    status = Column(String(32), default="OPEN", nullable=False)  # OPEN, UNDER_REVIEW, LOCKED_APPROVED, COLD_UNSOLVED
    is_historical_unsolved = Column(Boolean, default=False, nullable=False)
    assigned_officer_id = Column(Integer, ForeignKey("officers.id", ondelete="SET NULL"), nullable=True, index=True)
    approved_by_sho_id = Column(Integer, ForeignKey("officers.id", ondelete="SET NULL"), nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    summary = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    station = relationship("AuthorizedStation", back_populates="cases")
    assigned_officer = relationship("Officer", foreign_keys=[assigned_officer_id])
    approved_by_sho = relationship("Officer", foreign_keys=[approved_by_sho_id])
    evidence_files = relationship("EvidenceFile", back_populates="case", cascade="all, delete-orphan")
    entities = relationship("ExtractedEntity", back_populates="case", cascade="all, delete-orphan")
    cctv_logs = relationship("CCTVAnalysisLog", back_populates="case", cascade="all, delete-orphan")
    inconsistencies = relationship("WitnessInconsistency", back_populates="case", cascade="all, delete-orphan")
    timeline_events = relationship("TimelineEvent", back_populates="case", cascade="all, delete-orphan")


class EvidenceFile(Base):
    __tablename__ = "evidence_files"

    id = Column(Integer, primary_key=True, index=True)
    station_id = Column(Integer, ForeignKey("authorized_stations.id", ondelete="CASCADE"), nullable=False, index=True)
    case_id = Column(Integer, ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    filename = Column(String(255), nullable=False)
    file_type = Column(String(48), nullable=False)  # FIR_PDF, FORENSIC_PDF, WITNESS_STATEMENT, CRIME_SCENE_IMAGE, CCTV_VIDEO
    storage_path = Column(String(500), nullable=False)
    raw_text = Column(Text, nullable=True)
    page_count = Column(Integer, default=1, nullable=False)
    uploaded_by_officer_id = Column(Integer, ForeignKey("officers.id", ondelete="SET NULL"), nullable=True)
    uploaded_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    metadata_json = Column(Text, nullable=True)

    case = relationship("Case", back_populates="evidence_files")


class ExtractedEntity(Base):
    __tablename__ = "extracted_entities"

    id = Column(Integer, primary_key=True, index=True)
    station_id = Column(Integer, nullable=False, index=True)
    case_id = Column(Integer, ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    evidence_file_id = Column(Integer, ForeignKey("evidence_files.id", ondelete="CASCADE"), nullable=False, index=True)
    entity_type = Column(String(32), nullable=False, index=True)  # PERSON, VEHICLE, LOCATION, WEAPON, PHONE, DATETIME
    value = Column(String(255), nullable=False)
    normalized_value = Column(String(255), nullable=False, index=True)
    context_snippet = Column(Text, nullable=True)
    source_ref = Column(String(255), nullable=False)

    case = relationship("Case", back_populates="entities")


class CCTVAnalysisLog(Base):
    __tablename__ = "cctv_analysis_logs"

    id = Column(Integer, primary_key=True, index=True)
    station_id = Column(Integer, nullable=False, index=True)
    case_id = Column(Integer, ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    evidence_file_id = Column(Integer, ForeignKey("evidence_files.id", ondelete="CASCADE"), nullable=False, index=True)
    frame_number = Column(Integer, nullable=False)
    timestamp_sec = Column(Float, nullable=False)
    timestamp_label = Column(String(64), nullable=False)
    frame_image_path = Column(String(500), nullable=False)
    objects_detected = Column(Text, nullable=False)  # JSON list
    persons_detected = Column(Text, nullable=False)  # JSON list
    vehicles_detected = Column(Text, nullable=False)  # JSON list
    clothing_notes = Column(Text, nullable=True)
    anomalies = Column(Text, nullable=True)
    summary = Column(Text, nullable=False)
    confidence = Column(Float, default=0.88, nullable=False)

    case = relationship("Case", back_populates="cctv_logs")


class WitnessInconsistency(Base):
    __tablename__ = "witness_inconsistencies"

    id = Column(Integer, primary_key=True, index=True)
    station_id = Column(Integer, nullable=False, index=True)
    case_id = Column(Integer, ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    topic = Column(String(200), nullable=False)
    severity = Column(String(16), nullable=False)  # HIGH, MEDIUM, LOW
    witness_a_name = Column(String(150), nullable=False)
    witness_a_quote = Column(Text, nullable=False)
    witness_a_source = Column(String(255), nullable=False)
    witness_b_name = Column(String(150), nullable=False)
    witness_b_quote = Column(Text, nullable=False)
    witness_b_source = Column(String(255), nullable=False)
    explanation = Column(Text, nullable=False)
    is_verified_by_io = Column(Boolean, default=False, nullable=False)
    verified_by_officer_id = Column(Integer, ForeignKey("officers.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    case = relationship("Case", back_populates="inconsistencies")


class TimelineEvent(Base):
    __tablename__ = "timeline_events"

    id = Column(Integer, primary_key=True, index=True)
    station_id = Column(Integer, nullable=False, index=True)
    case_id = Column(Integer, ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    event_timestamp = Column(String(64), nullable=False, index=True)
    display_time = Column(String(80), nullable=False)
    source_type = Column(String(32), nullable=False)  # FIR, FORENSIC, WITNESS, CCTV, BLIND_SPOT
    source_ref = Column(String(255), nullable=False)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    is_blind_spot = Column(Boolean, default=False, nullable=False)
    gap_minutes = Column(Integer, nullable=True)

    case = relationship("Case", back_populates="timeline_events")
