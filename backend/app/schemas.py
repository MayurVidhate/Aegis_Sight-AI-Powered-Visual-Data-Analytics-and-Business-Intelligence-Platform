from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator


class ModelStatus(BaseModel):
    ready: bool
    model_path: str
    exists: bool
    class_names: list[str] = []
    ppe_capable: bool = False
    matched_rule_keys: list[str] = []
    unavailable_rule_keys: list[str] = []
    message: str


class AppSettingsOut(BaseModel):
    model_path: str
    confidence_threshold: float
    iou_threshold: float
    video_sample_fps: float
    max_video_frames: int
    max_upload_mb: int
    updated_at: datetime | None = None
    model: ModelStatus


class AppSettingsUpdate(BaseModel):
    model_path: str | None = None
    confidence_threshold: float | None = Field(default=None, ge=0.05, le=0.95)
    iou_threshold: float | None = Field(default=None, ge=0.05, le=0.95)
    video_sample_fps: float | None = Field(default=None, ge=0.1, le=15)
    max_video_frames: int | None = Field(default=None, ge=1, le=300)
    max_upload_mb: int | None = Field(default=None, ge=1, le=500)


class SafetyRuleOut(BaseModel):
    id: int
    name: str
    rule_key: str
    description: str
    class_aliases: list[str]
    person_aliases: list[str]
    enabled: bool
    severity: str
    class_available: bool | None = None


class SafetyRuleUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    class_aliases: list[str] | None = None
    person_aliases: list[str] | None = None
    enabled: bool | None = None
    severity: str | None = None


class DetectionOut(BaseModel):
    id: int
    frame_index: int
    timestamp_ms: int
    class_name: str
    confidence: float
    x1: float
    y1: float
    x2: float
    y2: float


class EvidenceOut(BaseModel):
    id: int
    frame_index: int
    timestamp_ms: int
    url: str


class ViolationOut(BaseModel):
    id: int
    job_id: str
    rule_id: int | None
    rule_name: str
    rule_key: str
    status: str
    reason: str
    frame_index: int
    timestamp_ms: int
    evidence_url: str | None
    notes: str | None
    created_at: datetime
    reviewed_at: datetime | None
    original_filename: str | None = None


class ViolationReviewIn(BaseModel):
    status: str
    notes: str | None = None


class JobSummary(BaseModel):
    id: str
    media_type: str
    original_filename: str
    status: str
    error_message: str | None
    frame_count: int
    detection_count: int
    violation_count: int
    created_at: datetime
    completed_at: datetime | None
    potential_count: int = 0
    confirmed_count: int = 0
    needs_review_count: int = 0


class JobDetail(JobSummary):
    model_path: str | None
    model_classes: list[str] = []
    detections: list[DetectionOut]
    violations: list[ViolationOut]
    evidence: list[EvidenceOut]


class DocumentAnalytics(BaseModel):
    total_documents: int = 0
    processed_documents: int = 0
    processing_documents: int = 0
    uploaded_documents: int = 0
    failed_documents: int = 0
    extracted_safety_rules: int = 0
    extracted_hazards: int = 0
    search_queries: int = 0


class DashboardStats(BaseModel):
    total_jobs: int
    completed_jobs: int
    failed_jobs: int
    processing_jobs: int
    total_detections: int
    potential_violations: int
    confirmed_violations: int
    needs_review: int
    cleared: int
    model: ModelStatus
    jobs_by_day: list[dict]
    violations_by_status: list[dict]
    recent_jobs: list[JobSummary]
    recent_violations: list[ViolationOut]
    violations_by_category: list[dict[str, int | str]]
    violations_by_day: list[dict[str, int | str]]
    document_intelligence: DocumentAnalytics = Field(default_factory=DocumentAnalytics)


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(default="", max_length=120)

    @field_validator("password")
    @classmethod
    def password_strength(cls, value: str) -> str:
        if value.strip() != value or " " in value.strip() and len(value.strip()) < 8:
            pass
        if not any(ch.isalpha() for ch in value) or not any(ch.isdigit() for ch in value):
            raise ValueError("Password must include at least one letter and one number.")
        return value


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: int
    email: EmailStr
    full_name: str
    created_at: datetime


class UserUpdateIn(BaseModel):
    full_name: str | None = Field(default=None, max_length=120)
    current_password: str | None = None
    new_password: str | None = Field(default=None, min_length=8, max_length=128)


class ForgotPasswordIn(BaseModel):
    email: EmailStr


class ForgotPasswordOut(BaseModel):
    message: str
    reset_url: str | None = None


class ResetPasswordIn(BaseModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)


class DocumentOut(BaseModel):
    id: str
    original_filename: str
    file_ext: str
    content_type: str
    size_bytes: int
    status: str
    error_message: str | None
    page_count: int
    char_count: int
    needs_ocr: bool
    created_at: datetime
    processed_at: datetime | None
    duplicate: bool = False


class DocumentPageOut(BaseModel):
    page_number: int
    text: str


class DocumentPreviewOut(BaseModel):
    document: DocumentOut
    pages: list[DocumentPageOut]


class ExtractedItemOut(BaseModel):
    id: int
    document_id: str
    document_name: str
    category: str
    content: str
    source_passage: str
    page_number: int
    created_at: datetime
    status: str


class KnowledgeSearchIn(BaseModel):
    query: str = Field(min_length=2, max_length=2000)
    limit: int = Field(default=8, ge=1, le=25)


class KnowledgeHitOut(BaseModel):
    document_id: str
    document_name: str
    page_number: int
    passage: str
    score: float


class KnowledgeSearchOut(BaseModel):
    query: str
    answer: str
    results: list[KnowledgeHitOut]


class KnowledgeStatisticsOut(BaseModel):
    total_documents: int
    processed_documents: int
    processing_documents: int
    failed_documents: int
    chunk_count: int
    extraction_count: int
    search_queries: int


class ReportQuery(BaseModel):
    status: str | None = None
    media_type: str | None = None
