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


class IncidentAnalytics(BaseModel):
    total_incidents: int = 0
    awaiting_approval_incidents: int = 0
    logged_incidents: int = 0
    incidents_by_status: list[dict[str, int | str]] = Field(default_factory=list)
    incidents_by_severity: list[dict[str, int | str]] = Field(default_factory=list)
    incidents_by_category: list[dict[str, int | str]] = Field(default_factory=list)
    incidents_by_day: list[dict[str, int | str]] = Field(default_factory=list)
    notification_outcomes: list[dict[str, int | str]] = Field(default_factory=list)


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
    incident_intelligence: IncidentAnalytics = Field(default_factory=IncidentAnalytics)


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(default="", max_length=120)

    @field_validator("password")
    @classmethod
    def password_strength(cls, value: str) -> str:
        if len(value.strip()) < 8:
            raise ValueError("Password must be at least 8 characters long.")
        if not any(ch.isalpha() for ch in value) or not any(ch.isdigit() for ch in value):
            raise ValueError("Password must include at least one letter and one number.")
        return value


class LoginIn(BaseModel):
    email: EmailStr
    password: str
    organization_id: int | None = None


class OrganizationSummaryOut(BaseModel):
    id: int
    name: str
    slug: str
    industry: str = ""
    logo_url: str | None = None
    status: str = "active"


class MembershipOut(BaseModel):
    id: int
    organization_id: int
    organization_name: str
    organization_slug: str
    organization_status: str
    organization_logo_url: str | None = None
    role: str
    role_label: str
    membership_status: str
    joined_at: datetime


class UserOut(BaseModel):
    id: int
    email: EmailStr
    full_name: str
    created_at: datetime
    is_active: bool = True
    is_platform_admin: bool = False
    last_login: datetime | None = None
    active_organization: OrganizationSummaryOut | None = None
    active_role: str | None = None
    permissions: list[str] = Field(default_factory=list)
    memberships: list[MembershipOut] = Field(default_factory=list)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut | None = None
    active_organization: OrganizationSummaryOut | None = None
    active_role: str | None = None
    permissions: list[str] = Field(default_factory=list)
    memberships: list[MembershipOut] = Field(default_factory=list)
    requires_org_selection: bool = False


class UserUpdateIn(BaseModel):
    full_name: str | None = Field(default=None, max_length=120)
    current_password: str | None = None
    new_password: str | None = Field(default=None, min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def new_password_strength(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if len(value.strip()) < 8:
            raise ValueError("New password must be at least 8 characters long.")
        if not any(ch.isalpha() for ch in value) or not any(ch.isdigit() for ch in value):
            raise ValueError("New password must include at least one letter and one number.")
        return value


class ForgotPasswordIn(BaseModel):
    email: EmailStr


class ForgotPasswordOut(BaseModel):
    message: str
    reset_url: str | None = None


class ResetPasswordIn(BaseModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def new_password_strength(cls, value: str) -> str:
        if len(value.strip()) < 8:
            raise ValueError("Password must be at least 8 characters long.")
        if not any(ch.isalpha() for ch in value) or not any(ch.isdigit() for ch in value):
            raise ValueError("Password must include at least one letter and one number.")
        return value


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


# ==========================================
# MILESTONE 3: AGENT & MULTIMODAL SCHEMAS
# ==========================================


class CitationOut(BaseModel):
    document_id: str
    document_name: str
    page_number: int
    passage: str
    relevance_score: float


class VisualDetectionItemOut(BaseModel):
    class_name: str
    confidence: float
    box: list[float]  # [x1, y1, x2, y2]
    status: str = "detected"


class VisualInspectionSummaryOut(BaseModel):
    worker_count: int = 0
    detected_ppe: list[str] = []
    missing_ppe: list[str] = []
    uncertain_items: list[str] = []
    annotated_evidence_url: str | None = None
    raw_detections: list[VisualDetectionItemOut] = []


class WorkflowStepStatus(BaseModel):
    name: str
    label: str
    status: str  # "idle" | "running" | "completed" | "failed" | "awaiting_approval" | "logged_dev" | "skipped" | "not_configured"
    message: str = ""
    duration_ms: float = 0.0


class IncidentSummaryOut(BaseModel):
    id: str
    title: str
    description: str
    category: str
    severity: str
    status: str
    assigned_supervisor: str
    visual_evidence_url: str | None = None
    policy_reference: str | None = None
    source_document: str | None = None
    page_number: int | None = None
    notification_status: str
    created_at: datetime
    reviewed_at: datetime | None = None
    reviewed_by: str | None = None


class AgentChatResponseOut(BaseModel):
    conversation_id: str
    message_id: str
    query: str
    answer: str
    visual_findings: VisualInspectionSummaryOut | None = None
    citations: list[CitationOut] = []
    incident: IncidentSummaryOut | None = None
    workflow_trace: list[WorkflowStepStatus] = []
    recommended_actions: list[str] = []
    created_at: datetime


class AgentConversationOut(BaseModel):
    id: str
    title: str
    message_count: int
    created_at: datetime
    updated_at: datetime


class AgentMessageOut(BaseModel):
    id: str
    conversation_id: str
    sender: str
    text: str
    image_url: str | None = None
    evidence_url: str | None = None
    citations: list[CitationOut] = []
    visual_findings: VisualInspectionSummaryOut | None = None
    workflow_trace: list[WorkflowStepStatus] = []
    incident: IncidentSummaryOut | None = None
    created_at: datetime


class IncidentApprovalIn(BaseModel):
    action: str = "approve"  # "approve" | "reject" | "escalate"
    notes: str | None = None
    assigned_supervisor: str | None = None


class EvaluationQueryDetail(BaseModel):
    question: str
    expected_document: str
    expected_page: int
    retrieved_document: str | None = None
    retrieved_page: int | None = None
    precision_at_k: float = 0.0
    recall_at_k: float = 0.0
    reciprocal_rank: float = 0.0
    grounded_score: float = 0.0
    hit_rate_at_k: float = 0.0


class EvaluationSummaryOut(BaseModel):
    evaluation_run_id: str
    dataset_name: str
    total_queries: int
    mean_precision_at_k: float
    mean_recall_at_k: float
    mean_reciprocal_rank: float
    mean_grounding_score: float
    mean_hit_rate_at_k: float = 0.0
    mean_visual_accuracy: float | None = None
    created_at: datetime
    queries: list[EvaluationQueryDetail] = []


# ==========================================
# MULTI-ORGANIZATION, RBAC & AUDIT SCHEMAS
# ==========================================


class OrganizationRegisterIn(BaseModel):
    company_name: str = Field(min_length=2, max_length=200)
    organization_email: EmailStr
    industry: str = Field(default="", max_length=120)
    description: str = Field(default="", max_length=1000)
    admin_full_name: str = Field(min_length=2, max_length=120)
    admin_email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def org_password_strength(cls, value: str) -> str:
        if len(value.strip()) < 8:
            raise ValueError("Password must be at least 8 characters long.")
        if not any(ch.isalpha() for ch in value) or not any(ch.isdigit() for ch in value):
            raise ValueError("Password must include at least one letter and one number.")
        return value


class OrganizationDetailOut(BaseModel):
    id: int
    name: str
    slug: str
    description: str = ""
    industry: str = ""
    contact_email: str = ""
    contact_phone: str = ""
    address: str = ""
    logo_url: str | None = None
    status: str = "active"
    preferences: dict = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime
    member_count: int = 0
    active_member_count: int = 0


class OrganizationUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    industry: str | None = Field(default=None, max_length=120)
    contact_email: str | None = Field(default=None, max_length=255)
    contact_phone: str | None = Field(default=None, max_length=64)
    address: str | None = Field(default=None, max_length=1000)
    preferences: dict | None = None


class OrganizationSwitchIn(BaseModel):
    organization_id: int


class OrganizationMemberDetailOut(BaseModel):
    id: int
    organization_id: int
    user_id: int
    full_name: str
    email: str
    role: str
    role_label: str
    membership_status: str
    user_is_active: bool
    last_login: datetime | None = None
    invited_at: datetime | None = None
    joined_at: datetime


class OrganizationMemberUpdateIn(BaseModel):
    role: str | None = None
    membership_status: str | None = None  # "active" | "deactivated"


class InvitationCreateIn(BaseModel):
    email: EmailStr
    role: str = "viewer"


class InvitationOut(BaseModel):
    id: int
    organization_id: int
    email: str
    role: str
    role_label: str
    status: str  # "pending" | "accepted" | "expired" | "revoked"
    expires_at: datetime
    accepted_at: datetime | None = None
    revoked_at: datetime | None = None
    created_at: datetime
    invited_by_email: str | None = None
    invite_url: str | None = None


class InvitationPreviewOut(BaseModel):
    organization_name: str
    organization_slug: str
    email: str
    role: str
    role_label: str
    expires_at: datetime
    account_exists: bool


class InvitationAcceptIn(BaseModel):
    token: str = Field(min_length=16, max_length=256)
    full_name: str | None = Field(default=None, max_length=120)
    password: str | None = Field(default=None, min_length=8, max_length=128)


class ActivityLogOut(BaseModel):
    id: int
    organization_id: int | None = None
    organization_name: str | None = None
    user_id: int | None = None
    user_email: str | None = None
    user_name: str | None = None
    action: str
    resource_type: str
    resource_id: str | None = None
    description: str
    created_at: datetime


class OrgAdminOverviewOut(BaseModel):
    organization: OrganizationDetailOut
    total_users: int
    active_users: int
    pending_invitations: int
    total_jobs: int
    total_documents: int
    total_incidents: int
    confirmed_violations: int
    pending_reviews: int
    recent_activities: list[ActivityLogOut] = Field(default_factory=list)


class PlatformStatsOut(BaseModel):
    total_organizations: int
    active_organizations: int
    suspended_organizations: int
    total_users: int
    active_users: int
    total_jobs: int
    total_incidents: int
    total_documents: int
    total_violations: int


class PlatformOrganizationOut(BaseModel):
    id: int
    name: str
    slug: str
    industry: str = ""
    contact_email: str = ""
    status: str
    member_count: int = 0
    job_count: int = 0
    incident_count: int = 0
    document_count: int = 0
    violation_count: int = 0
    created_at: datetime
    updated_at: datetime


class PlatformOrgCreateIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    industry: str = Field(default="", max_length=120)
    contact_email: EmailStr
    description: str = Field(default="", max_length=1000)
    admin_email: EmailStr | None = None


class PlatformOrgStatusUpdateIn(BaseModel):
    status: str  # "active" | "suspended"


class PlatformUserOut(BaseModel):
    id: int
    full_name: str
    email: str
    is_active: bool
    is_platform_admin: bool
    organization_count: int
    last_login: datetime | None = None
    created_at: datetime
