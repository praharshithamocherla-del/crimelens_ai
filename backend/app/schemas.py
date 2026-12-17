from datetime import datetime
from typing import Any, List, Optional
from pydantic import BaseModel, Field


# --- Auth & System ---
class LoginRequest(BaseModel):
    station_code: str = Field(..., min_length=2, max_length=64)
    station_access_key: str = Field(..., min_length=4, max_length=128)
    badge_id: str = Field(..., min_length=2, max_length=64)
    password: str = Field(..., min_length=4, max_length=128)


class OfficerInfo(BaseModel):
    id: int
    station_id: int
    station_code: str
    station_name: str
    district: str
    badge_id: str
    full_name: str
    rank: str
    role: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    officer: OfficerInfo


class SystemStatusResponse(BaseModel):
    ai_mode: str  # "LIVE" | "DEMO"
    ai_banner: str
    gemini_model: str
    system_name: str = "CrimeLens AI – Intelligent Police Investigation System"


# --- Super Admin: Stations & Audit ---
class StationCreateRequest(BaseModel):
    station_code: str = Field(..., min_length=3, max_length=64)
    station_name: str = Field(..., min_length=3, max_length=200)
    district: str = Field(..., min_length=2, max_length=120)
    sho_badge_id: Optional[str] = Field(None, min_length=2, max_length=64)
    sho_full_name: Optional[str] = Field(None, min_length=2, max_length=150)
    sho_password: Optional[str] = Field(None, min_length=6, max_length=128)


class StationResponse(BaseModel):
    id: int
    station_code: str
    station_name: str
    district: str
    is_active: bool
    created_at: datetime
    revoked_at: Optional[datetime] = None
    officer_count: int = 0
    case_count: int = 0


class StationCreateResponse(BaseModel):
    station: StationResponse
    generated_station_access_key: str
    sho_created_badge_id: Optional[str] = None


class StationKeyResetResponse(BaseModel):
    station_code: str
    new_station_access_key: str


class AuditLogResponse(BaseModel):
    id: int
    timestamp: datetime
    station_id: Optional[int]
    station_code: Optional[str]
    officer_id: Optional[int]
    badge_id: Optional[str]
    action: str
    resource_type: Optional[str]
    resource_id: Optional[str]
    status: str
    ip_address: Optional[str]
    details: Optional[str]


# --- Station SHO: Officers ---
class OfficerCreateRequest(BaseModel):
    badge_id: str = Field(..., min_length=2, max_length=64)
    full_name: str = Field(..., min_length=2, max_length=150)
    rank: str = Field(..., min_length=2, max_length=100)
    role: str = Field(default="INVESTIGATING_OFFICER")  # STATION_SHO or INVESTIGATING_OFFICER
    password: str = Field(..., min_length=6, max_length=128)


class OfficerResponse(BaseModel):
    id: int
    station_id: int
    badge_id: str
    full_name: str
    rank: str
    role: str
    is_active: bool
    failed_attempts: int
    locked_until: Optional[datetime] = None
    created_at: datetime


# --- Cases ---
class CaseCreateRequest(BaseModel):
    case_number: str = Field(..., min_length=3, max_length=64)
    title: str = Field(..., min_length=3, max_length=255)
    crime_type: str = Field(..., min_length=2, max_length=100)
    modus_operandi: str = Field(..., min_length=5)
    weapon_used: Optional[str] = None
    location: str = Field(..., min_length=2, max_length=255)
    incident_date: str = Field(..., min_length=4, max_length=64)
    assigned_officer_id: Optional[int] = None
    summary: Optional[str] = None


class CaseAssignRequest(BaseModel):
    assigned_officer_id: int


class CaseResponse(BaseModel):
    id: int
    station_id: int
    case_number: str
    title: str
    crime_type: str
    modus_operandi: str
    weapon_used: Optional[str]
    location: str
    incident_date: str
    status: str
    is_historical_unsolved: bool
    assigned_officer_id: Optional[int]
    assigned_officer_name: Optional[str] = None
    assigned_officer_badge: Optional[str] = None
    approved_by_sho_id: Optional[int]
    approved_at: Optional[datetime]
    summary: Optional[str]
    created_at: datetime
    evidence_count: int = 0
    entity_count: int = 0
    inconsistency_count: int = 0


# --- Evidence & Entities & CCTV ---
class EvidenceFileResponse(BaseModel):
    id: int
    case_id: int
    filename: str
    file_type: str
    page_count: int
    uploaded_at: datetime
    raw_text_preview: str


class ExtractedEntityResponse(BaseModel):
    id: int
    evidence_file_id: int
    entity_type: str
    value: str
    normalized_value: str
    context_snippet: Optional[str]
    source_ref: str


class CCTVLogResponse(BaseModel):
    id: int
    evidence_file_id: int
    frame_number: int
    timestamp_sec: float
    timestamp_label: str
    frame_url: str
    objects_detected: List[str]
    persons_detected: List[str]
    vehicles_detected: List[str]
    clothing_notes: Optional[str]
    anomalies: Optional[str]
    summary: str
    confidence: float


# --- Inconsistencies ---
class WitnessInconsistencyResponse(BaseModel):
    id: int
    case_id: int
    topic: str
    severity: str
    witness_a_name: str
    witness_a_quote: str
    witness_a_source: str
    witness_b_name: str
    witness_b_quote: str
    witness_b_source: str
    explanation: str
    is_verified_by_io: bool
    verified_by_officer_id: Optional[int]


class InconsistencyVerifyRequest(BaseModel):
    is_verified_by_io: bool


# --- Similarity ---
class SimilarCaseMatch(BaseModel):
    reference_code: str  # Anonymized if cross-station (e.g. "EXT-HIST-004" or local case_number)
    is_same_station: bool
    crime_type: str
    modus_operandi_pattern: str
    weapon_category: Optional[str]
    region_hint: str
    incident_period: str
    similarity_percent: float
    shared_attributes: List[str]
    privacy_notice: str


# --- Timeline ---
class TimelineEventResponse(BaseModel):
    id: int
    event_timestamp: str
    display_time: str
    source_type: str
    source_ref: str
    title: str
    description: str
    is_blind_spot: bool
    gap_minutes: Optional[int] = None


# --- Graph ---
class GraphNode(BaseModel):
    id: str
    type: str
    position: dict[str, float]
    data: dict[str, Any]


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    label: str
    animated: bool = False
    data: dict[str, Any] = {}


class CaseGraphResponse(BaseModel):
    nodes: List[GraphNode]
    edges: List[GraphEdge]
    stats: dict[str, int]


# --- Guarded RAG Chatbot ---
class ChatQueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1500)


class CitationSnippet(BaseModel):
    filename: str
    page_or_timestamp: str
    similarity: float
    excerpt: str


class ChatQueryResponse(BaseModel):
    status: str  # "VERIFIED" | "REFUSED_GUARDRAIL" | "INSUFFICIENT_EVIDENCE"
    answer: str
    verified_grounded: bool
    confidence_score: float
    citations: List[CitationSnippet]
    guardrail_layer_triggered: Optional[str] = None
    disclaimer: str = "AI-Assisted Analysis — Requires Investigating Officer Verification."
    ai_mode: str
