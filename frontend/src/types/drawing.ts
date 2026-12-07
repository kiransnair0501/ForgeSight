export interface Drawing {
  id: string;
  original_filename: string;
  content_type: string;
  file_extension: string;
  file_size_bytes: number;
  sha256: string;
  upload_status: string;
  has_analysis: boolean;
  thumbnail_url: string | null;
  download_url: string;
  created_at: string;
}

export interface DrawingListResponse {
  items: Drawing[];
}

export interface PreprocessingArtifact {
  id: string;
  drawing_id: string;
  page_number: number;
  source_width: number;
  source_height: number;
  processed_width: number;
  processed_height: number;
  skew_angle_degrees: number;
  perspective_corrected: boolean;
  contour_count: number;
  pipeline_version: string;
  processing_steps: string[];
  processed_image_url: string;
  created_at: string;
}

export interface PreprocessingRunResponse {
  drawing_id: string;
  artifact_count: number;
  artifacts: PreprocessingArtifact[];
}

export interface OCRBlock {
  id: string;
  text: string;
  confidence: number;
  polygon: [number, number][];
  review_status: "pending" | "accepted" | "corrected" | "rejected";
  reviewed_text: string | null;
  source: "model" | "manual";
}

export type OCRReviewStatus = "accepted" | "corrected" | "rejected";

export interface DimensionCandidate {
  id: string;
  raw_text: string;
  kind: "diameter" | "radius" | "angle" | "thread" | "hole_callout" | "square" | "linear" | "numeric_callout";
  value: string;
  unit: string | null;
  confidence: number;
  polygon: [number, number][];
  component_ocr_ids?: string[] | null;
}

export interface GeometryPrimitive {
  id: string;
  kind: "line" | "circle";
  points: [number, number][];
  center: [number, number] | null;
  radius: number | null;
  confidence: number;
}

export interface AnalysisPage {
  id: string;
  page_number: number;
  image_width: number;
  image_height: number;
  processed_image_url: string;
  pipeline_version: string;
  ocr_blocks: OCRBlock[];
  dimension_candidates: DimensionCandidate[];
  geometry_primitives: GeometryPrimitive[];
  created_at: string;
}

export interface DrawingAnalysis {
  drawing_id: string;
  page_count: number;
  pages: AnalysisPage[];
}

export interface AnalysisJob {
  id: string;
  drawing_id: string;
  filename: string;
  phase: "preparing" | "analyzing" | "saving" | "completed" | "cancelled" | "failed";
  pages_completed: number;
  pages_total: number | null;
  cancel_requested: boolean;
  error: string | null;
}
