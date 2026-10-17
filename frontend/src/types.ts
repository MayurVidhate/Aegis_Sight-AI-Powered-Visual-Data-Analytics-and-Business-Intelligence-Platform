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
  violations_by_category=violations_by_category,
  violations_by_day=violations_by_day,
  recent_jobs: JobSummary[];
  recent_violations: Violation[];
};
