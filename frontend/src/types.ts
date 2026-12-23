export type ModelStatus = {
  ready: boolean;
  model_path: string;
  exists: boolean;
  class_names: string[];
  ppe_capable: boolean;
  matched_rule_keys: string[];
  unavailable_rule_keys: string[];
  message: string;
};

export type AppSettings = {
  model_path: string;
  confidence_threshold: number;
  iou_threshold: number;
  video_sample_fps: number;
  max_video_frames: number;
  max_upload_mb: number;
  updated_at: string | null;
  model: ModelStatus;
};

export type SafetyRule = {
  id: number;
  name: string;
  rule_key: string;
  description: string;
  class_aliases: string[];
  person_aliases: string[];
  enabled: boolean;
  severity: string;
  class_available: boolean | null;
};

export type Detection = {
  id: number;
  frame_index: number;
  timestamp_ms: number;
  class_name: string;
  confidence: number;
  x1: number;
  y1: number;
  x2: number;
  y2: number;
};

export type Evidence = {
  id: number;
  frame_index: number;
  timestamp_ms: number;
  url: string;
};

export type Violation = {
  id: number;
  job_id: string;
  rule_id: number | null;
  rule_name: string;
  rule_key: string;
  status: string;
  reason: string;
  frame_index: number;
  timestamp_ms: number;
  evidence_url: string | null;
  notes: string | null;
  created_at: string;
  reviewed_at: string | null;
  original_filename: string | null;
};

export type JobSummary = {
  id: string;
  media_type: string;
  original_filename: string;
  status: string;
  error_message: string | null;
  frame_count: number;
  detection_count: number;
  violation_count: number;
  created_at: string;
  completed_at: string | null;
  potential_count: number;
  confirmed_count: number;
  needs_review_count: number;
};

export type JobDetail = JobSummary & {
  model_path: string | null;
  model_classes: string[];
  detections: Detection[];
  violations: Violation[];
  evidence: Evidence[];
};

export type DocumentAnalytics = {
  total_documents: number;
  processed_documents: number;
  processing_documents: number;
  uploaded_documents: number;
  failed_documents: number;
  extracted_safety_rules: number;
  extracted_hazards: number;
  search_queries: number;
};

export type DashboardStats = {
  total_jobs: number;
  completed_jobs: number;
  failed_jobs: number;
  processing_jobs: number;
  total_detections: number;
  potential_violations: number;
  confirmed_violations: number;
  needs_review: number;
  cleared: number;
  model: ModelStatus;
  jobs_by_day: { date: string; jobs: number }[];
  violations_by_status: { status: string; count: number }[];
  violations_by_category: { category: string; count: number }[];
  violations_by_day: { date: string; violations: number }[];
  recent_jobs: JobSummary[];
  recent_violations: Violation[];
  document_intelligence?: DocumentAnalytics;
  incident_intelligence?: IncidentAnalytics;
};

export type IncidentAnalytics = {
  total_incidents: number;
  awaiting_approval_incidents: number;
  logged_incidents: number;
  incidents_by_status: { status: string; count: number }[];
  incidents_by_severity: { severity: string; count: number }[];
  incidents_by_category: { category: string; count: number }[];
  incidents_by_day: { date: string; incidents: number }[];
  notification_outcomes: { status: string; count: number }[];
};

export type OrganizationRole = "org_admin" | "safety_officer" | "supervisor" | "viewer";

export type OrganizationSummary = {
  id: number;
  name: string;
  slug: string;
  industry: string;
  logo_url: string | null;
  status: "active" | "suspended";
};

export type Membership = {
  id: number;
  organization_id: number;
  organization_name: string;
  organization_slug: string;
  organization_status: "active" | "suspended";
  organization_logo_url: string | null;
  role: OrganizationRole;
  role_label: string;
  membership_status: "active" | "deactivated";
  joined_at: string;
};

export type User = {
  id: number;
  email: string;
  full_name: string;
  created_at: string;
  is_active?: boolean;
  is_platform_admin?: boolean;
  last_login?: string | null;
  active_organization?: OrganizationSummary | null;
  active_role?: OrganizationRole | null;
  permissions?: string[];
  memberships?: Membership[];
};

export type AuthToken = {
  access_token: string;
  token_type: string;
  user?: User | null;
  active_organization?: OrganizationSummary | null;
  active_role?: OrganizationRole | null;
  permissions?: string[];
  memberships?: Membership[];
  requires_org_selection?: boolean;
};

export type OrganizationDetail = {
  id: number;
  name: string;
  slug: string;
  description: string;
  industry: string;
  contact_email: string;
  contact_phone: string;
  address: string;
  logo_url: string | null;
  status: "active" | "suspended";
  preferences: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  member_count: number;
  active_member_count: number;
};

export type OrganizationMemberDetail = {
  id: number;
  organization_id: number;
  user_id: number;
  full_name: string;
  email: string;
  role: OrganizationRole;
  role_label: string;
  membership_status: "active" | "deactivated";
  user_is_active: boolean;
  last_login: string | null;
  invited_at: string | null;
  joined_at: string;
};

export type OrganizationInvitation = {
  id: number;
  organization_id: number;
  email: string;
  role: OrganizationRole;
  role_label: string;
  status: "pending" | "accepted" | "expired" | "revoked";
  expires_at: string;
  accepted_at: string | null;
  revoked_at: string | null;
  created_at: string;
  invited_by_email: string | null;
  invite_url?: string | null;
};

export type InvitationPreview = {
  organization_name: string;
  organization_slug: string;
  email: string;
  role: OrganizationRole;
  role_label: string;
  expires_at: string;
  account_exists: boolean;
};

export type ActivityLogItem = {
  id: number;
  organization_id: number | null;
  organization_name: string | null;
  user_id: number | null;
  user_email: string | null;
  user_name: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  description: string;
  created_at: string;
};

export type OrgAdminOverview = {
  organization: OrganizationDetail;
  total_users: number;
  active_users: number;
  pending_invitations: number;
  total_jobs: number;
  total_documents: number;
  total_incidents: number;
  confirmed_violations: number;
  pending_reviews: number;
  recent_activities: ActivityLogItem[];
};

export type PlatformStats = {
  total_organizations: number;
  active_organizations: number;
  suspended_organizations: number;
  total_users: number;
  active_users: number;
  total_jobs: number;
  total_incidents: number;
  total_documents: number;
  total_violations: number;
};

export type PlatformOrganization = {
  id: number;
  name: string;
  slug: string;
  industry: string;
  contact_email: string;
  status: "active" | "suspended";
  member_count: number;
  job_count: number;
  incident_count: number;
  document_count: number;
  violation_count: number;
  created_at: string;
  updated_at: string;
};

export type PlatformUser = {
  id: number;
  full_name: string;
  email: string;
  is_active: boolean;
  is_platform_admin: boolean;
  organization_count: number;
  last_login: string | null;
  created_at: string;
};

export type SafetyDocument = {
  id: string;
  original_filename: string;
  file_ext: string;
  content_type: string;
  size_bytes: number;
  status: "uploaded" | "processing" | "processed" | "failed";
  error_message: string | null;
  page_count: number;
  char_count: number;
  needs_ocr: boolean;
  created_at: string;
  processed_at: string | null;
  duplicate?: boolean;
};

export type DocumentPage = {
  page_number: number;
  text: string;
};

export type DocumentPreview = {
  document: SafetyDocument;
  pages: DocumentPage[];
};

export type ExtractedSafetyItem = {
  id: number;
  document_id: string;
  document_name: string;
  category: string;
  content: string;
  source_passage: string;
  page_number: number;
  created_at: string;
  status: string;
};

export type KnowledgeHit = {
  document_id: string;
  document_name: string;
  page_number: number;
  passage: string;
  score: number;
};

export type KnowledgeSearchResponse = {
  query: string;
  answer: string;
  results: KnowledgeHit[];
};


// ==========================================
// MILESTONE 3: AGENT & MULTIMODAL TYPES
// ==========================================

export type Citation = {
  document_id: string;
  document_name: string;
  page_number: number;
  passage: string;
  relevance_score: number;
};

export type VisualDetectionItem = {
  class_name: string;
  confidence: number;
  box: [number, number, number, number];
  status: string;
};

export type VisualInspectionSummary = {
  worker_count: number;
  detected_ppe: string[];
  missing_ppe: string[];
  uncertain_items: string[];
  annotated_evidence_url: string | null;
  raw_detections: VisualDetectionItem[];
};

export type WorkflowStep = {
  name: string;
  label: string;
  status: "idle" | "running" | "completed" | "failed" | "awaiting_approval" | "logged_dev" | "skipped" | "not_configured";
  message: string;
  duration_ms: number;
};

export type SafetyIncident = {
  id: string;
  title: string;
  description: string;
  category: string;
  severity: "low" | "medium" | "high" | "critical";
  status: "awaiting_approval" | "logged" | "escalated" | "resolved" | "rejected";
  assigned_supervisor: string;
  visual_evidence_url: string | null;
  policy_reference: string | null;
  source_document: string | null;
  page_number: number | null;
  notification_status: "pending" | "sent" | "logged_dev" | "failed" | "not_configured";
  created_at: string;
  reviewed_at: string | null;
  reviewed_by: string | null;
};

export type AgentChatResponse = {
  conversation_id: string;
  message_id: string;
  query: string;
  answer: string;
  visual_findings: VisualInspectionSummary | null;
  citations: Citation[];
  incident: SafetyIncident | null;
  workflow_trace: WorkflowStep[];
  recommended_actions: string[];
  created_at: string;
};

export type AgentConversation = {
  id: string;
  title: string;
  message_count: number;
  created_at: string;
  updated_at: string;
};

export type AgentMessage = {
  id: string;
  conversation_id: string;
  sender: "user" | "agent";
  text: string;
  image_url: string | null;
  evidence_url: string | null;
  citations: Citation[];
  visual_findings: VisualInspectionSummary | null;
  workflow_trace: WorkflowStep[];
  incident: SafetyIncident | null;
  created_at: string;
};

export type EvaluationQueryDetail = {
  question: string;
  expected_document: string;
  expected_page: number;
  retrieved_document: string | null;
  retrieved_page: number | null;
  precision_at_k: number;
  recall_at_k: number;
  reciprocal_rank: number;
  grounded_score: number;
  hit_rate_at_k: number;
};

export type EvaluationSummary = {
  evaluation_run_id: string;
  dataset_name: string;
  total_queries: number;
  mean_precision_at_k: number;
  mean_recall_at_k: number;
  mean_reciprocal_rank: number;
  mean_grounding_score: number;
  mean_hit_rate_at_k: number;
  mean_visual_accuracy: number | null;
  created_at: string;
  queries: EvaluationQueryDetail[];
};
