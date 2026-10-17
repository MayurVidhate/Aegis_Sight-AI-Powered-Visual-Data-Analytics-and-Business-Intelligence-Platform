from datetime import datetime

from pydantic import BaseModel, Field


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


class ReportQuery(BaseModel):
    status: str | None = None
    media_type: str | None = None
