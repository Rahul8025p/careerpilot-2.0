export interface ApiErrorDetail {
  code: string;
  message: string;
  details?: unknown;
}

export interface ApiErrorEnvelope {
  error: ApiErrorDetail;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  target_role?: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface StructuredCandidateProfile {
  education: string[];
  experience: string[];
  projects: string[];
  skills: string[];
  achievements: string[];
  certifications: string[];
}

export interface Resume {
  id: string;
  user_id: string;
  title: string;
  original_filename?: string | null;
  file_type?: string | null;
  mime_type?: string | null;
  file_size_bytes?: number | null;
  storage_path?: string | null;
  checksum_sha256?: string | null;
  raw_text: string;
  parsed_data?: StructuredCandidateProfile | null;
  created_at: string;
  updated_at: string;
}

export interface ResumeVersion {
  id: string;
  resume_id: string;
  version_number: number;
  label?: string | null;
  content_text: string;
  structured_content?: StructuredCandidateProfile | null;
  optimization_notes?: string | null;
  source: "manual" | "ai_optimized";
  is_active: boolean;
  created_at: string;
}

export type JobStatus =
  | "saved"
  | "analyzing"
  | "applied"
  | "interviewing"
  | "archived";

export interface ExtractedJobRequirements {
  required_skills: string[];
  preferred_skills: string[];
  technologies: string[];
  experience_requirements: string[];
  education_requirements: string[];
}

export interface Job {
  id: string;
  user_id: string;
  title: string;
  company?: string | null;
  location?: string | null;
  job_url?: string | null;
  description: string;
  extracted_requirements?: ExtractedJobRequirements | null;
  status: JobStatus;
  created_at: string;
  updated_at: string;
}

export interface ScoreBreakdown {
  overall_score: number;
  required_skills_score: number;
  technologies_score: number;
  preferred_skills_score: number;
  weights_used: Record<string, number>;
  explanation: string;
}

export interface RelevantProject {
  project: string;
  relevance_reason: string;
  matched_requirements: string[];
}

export interface ResumeJobAnalysisOutput {
  job_requirements: ExtractedJobRequirements;
  matching_skills: string[];
  missing_skills: string[];
  relevant_projects: RelevantProject[];
  strengths: string[];
  weaknesses: string[];
  match_score: number;
  score_breakdown: ScoreBreakdown;
  analysis_summary: string;
  recommendations: string[];
}

export interface JobMatch {
  id: string;
  resume_id: string;
  resume_version_id?: string | null;
  job_id: string;
  match_score?: number | null;
  status: "pending" | "analyzed" | "failed";
  matched_skills?: string[] | null;
  missing_skills?: string[] | null;
  analysis_summary?: string | null;
  recommendations?: {
    score_breakdown?: ScoreBreakdown;
    relevant_projects?: RelevantProject[];
    strengths?: string[];
    weaknesses?: string[];
    actionable_recommendations?: string[];
  } | null;
  created_at: string;
  updated_at: string;
}

export interface AnalyzeResumeJobResponse {
  job_match_id: string;
  resume_id: string;
  resume_version_id?: string | null;
  job_id: string;
  analysis: ResumeJobAnalysisOutput;
}

export interface ResumeIndexResponse {
  resume_id: string;
  resume_version_id?: string | null;
  chunks_indexed: number;
  sections: string[];
}

export interface RetrievedEvidence {
  chunk_id: string;
  section: string;
  content: string;
  similarity_score: number;
}

export interface OptimizationChange {
  id: string;
  optimization_id: string;
  category: string;
  target_section: string;
  original_text: string;
  proposed_text: string;
  supporting_evidence: string;
  evidence_chunk_ids?: string[] | null;
  rationale: string;
  validation_status: "verified" | "rejected_unsupported";
  validation_notes?: string | null;
  approval_status: "pending" | "accepted" | "rejected";
  reviewed_at?: string | null;
  created_at: string;
}

export interface ResumeOptimization {
  id: string;
  user_id: string;
  resume_id: string;
  base_version_id?: string | null;
  job_id: string;
  job_match_id?: string | null;
  applied_version_id?: string | null;
  status: string;
  summary?: string | null;
  reordered_skills?: string[] | null;
  retrieved_evidence?: RetrievedEvidence[] | null;
  changes: OptimizationChange[];
  created_at: string;
  updated_at: string;
}

export interface ApplyOptimizationResponse {
  optimization_id: string;
  new_version_id: string;
  version_number: number;
  label?: string | null;
  applied_change_count: number;
  content_text: string;
}

export interface InterviewQuestionItem {
  question: string;
  category: "technical" | "project" | "behavioral" | "missing_skill";
  focus_area: string;
  difficulty: "easy" | "medium" | "hard";
  why_asked: string;
  key_points_to_cover: string[];
  preparation_tip: string;
}

export interface InterviewPrepOutput {
  technical_questions: InterviewQuestionItem[];
  project_questions: InterviewQuestionItem[];
  behavioral_questions: InterviewQuestionItem[];
  missing_skill_questions: InterviewQuestionItem[];
  overall_strategy: string;
}

export interface InterviewPrepSession {
  id: string;
  user_id: string;
  resume_id: string;
  resume_version_id?: string | null;
  job_id: string;
  job_match_id?: string | null;
  prep_data: InterviewPrepOutput;
  created_at: string;
}
