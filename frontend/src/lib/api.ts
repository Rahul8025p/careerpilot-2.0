import type {
  AnalyzeResumeJobResponse,
  ApiErrorEnvelope,
  ApplyOptimizationResponse,
  InterviewPrepSession,
  Job,
  JobMatch,
  Resume,
  ResumeIndexResponse,
  ResumeOptimization,
  ResumeVersion,
  OptimizationChange,
  TokenResponse,
  User,
} from "@/types/api";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || "/api/v1";
const TOKEN_STORAGE_KEY = "careerpilot_access_token";

export class ApiError extends Error {
  status: number;
  code: string;
  details?: unknown;

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

let unauthorizedHandler: (() => void) | null = null;
export function registerUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

async function apiFetch<T>(
  path: string,
  options: RequestInit & { skipAuth?: boolean } = {}
): Promise<T> {
  const { skipAuth = false, headers: customHeaders, body, ...rest } = options;
  const headers = new Headers(customHeaders);

  const isFormData =
    typeof FormData !== "undefined" && body instanceof FormData;
  if (!isFormData && body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const token = getStoredToken();
  if (!skipAuth && token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...rest,
    headers,
    body,
  });

  if (response.status === 204) {
    return undefined as T;
  }

  let data: unknown = null;
  try {
    data = await response.json();
  } catch {
    // Non-JSON response body
  }

  if (!response.ok) {
    const errBody = data as Partial<ApiErrorEnvelope> | null;
    const code = errBody?.error?.code || `HTTP_${response.status}`;
    const message =
      errBody?.error?.message ||
      response.statusText ||
      "Request failed. Please try again.";
    const details = errBody?.error?.details;

    if (response.status === 401 && !skipAuth) {
      setStoredToken(null);
      unauthorizedHandler?.();
    }

    throw new ApiError(response.status, code, message, details);
  }

  return data as T;
}

export const api = {
  // Auth
  register(payload: {
    email: string;
    password: string;
    full_name: string;
    target_role?: string;
  }): Promise<User> {
    return apiFetch<User>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
      skipAuth: true,
    });
  },

  login(payload: { email: string; password: string }): Promise<TokenResponse> {
    return apiFetch<TokenResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
      skipAuth: true,
    });
  },

  me(): Promise<User> {
    return apiFetch<User>("/auth/me");
  },

  // Resumes & Versions
  listResumes(): Promise<Resume[]> {
    return apiFetch<Resume[]>("/resumes");
  },

  getResume(resumeId: string): Promise<Resume> {
    return apiFetch<Resume>(`/resumes/${resumeId}`);
  },

  uploadResume(file: File, title?: string): Promise<Resume> {
    const formData = new FormData();
    formData.append("file", file);
    if (title && title.trim()) {
      formData.append("title", title.trim());
    }
    return apiFetch<Resume>("/resumes/upload", {
      method: "POST",
      body: formData,
    });
  },

  createTextResume(payload: { title: string; raw_text: string }): Promise<Resume> {
    return apiFetch<Resume>("/resumes", {
      method: "POST",
      body: JSON.stringify({ ...payload, file_type: "text" }),
    });
  },

  listResumeVersions(resumeId: string): Promise<ResumeVersion[]> {
    return apiFetch<ResumeVersion[]>(`/resumes/${resumeId}/versions`);
  },

  indexResume(resumeId: string): Promise<ResumeIndexResponse> {
    return apiFetch<ResumeIndexResponse>(`/resumes/${resumeId}/index`, {
      method: "POST",
    });
  },

  // Jobs
  listJobs(): Promise<Job[]> {
    return apiFetch<Job[]>("/jobs");
  },

  createJob(payload: {
    title: string;
    company?: string;
    location?: string;
    description: string;
  }): Promise<Job> {
    return apiFetch<Job>("/jobs", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  // Analysis & Job Matches
  analyzeMatch(payload: {
    resume_id: string;
    job_id: string;
    resume_version_id?: string;
  }): Promise<AnalyzeResumeJobResponse> {
    return apiFetch<AnalyzeResumeJobResponse>("/analysis/resume-job", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  listJobMatches(): Promise<JobMatch[]> {
    return apiFetch<JobMatch[]>("/job-matches");
  },

  // Optimization
  runOptimization(payload: {
    resume_id: string;
    job_id: string;
    resume_version_id?: string;
    job_match_id?: string;
  }): Promise<ResumeOptimization> {
    return apiFetch<ResumeOptimization>("/optimization/run", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  listOptimizations(): Promise<ResumeOptimization[]> {
    return apiFetch<ResumeOptimization[]>("/optimization");
  },

  getOptimization(optimizationId: string): Promise<ResumeOptimization> {
    return apiFetch<ResumeOptimization>(`/optimization/${optimizationId}`);
  },

  acceptChange(
    optimizationId: string,
    changeId: string
  ): Promise<OptimizationChange> {
    return apiFetch<OptimizationChange>(
      `/optimization/${optimizationId}/changes/${changeId}/accept`,
      { method: "POST" }
    );
  },

  rejectChange(
    optimizationId: string,
    changeId: string
  ): Promise<OptimizationChange> {
    return apiFetch<OptimizationChange>(
      `/optimization/${optimizationId}/changes/${changeId}/reject`,
      { method: "POST" }
    );
  },

  acceptAllVerified(
    optimizationId: string,
    payload: { apply_immediately?: boolean; version_label?: string } = {
      apply_immediately: false,
    }
  ): Promise<ResumeOptimization | ApplyOptimizationResponse> {
    return apiFetch<ResumeOptimization | ApplyOptimizationResponse>(
      `/optimization/${optimizationId}/accept-all`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  },

  applyOptimization(
    optimizationId: string,
    versionLabel?: string
  ): Promise<ApplyOptimizationResponse> {
    const query = versionLabel
      ? `?version_label=${encodeURIComponent(versionLabel)}`
      : "";
    return apiFetch<ApplyOptimizationResponse>(
      `/optimization/${optimizationId}/apply${query}`,
      { method: "POST" }
    );
  },

  // Interview Preparation
  generateInterviewPrep(payload: {
    resume_id: string;
    job_id: string;
    resume_version_id?: string;
    job_match_id?: string;
    questions_per_category?: number;
  }): Promise<InterviewPrepSession> {
    return apiFetch<InterviewPrepSession>("/interview-prep/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  listInterviewPrep(): Promise<InterviewPrepSession[]> {
    return apiFetch<InterviewPrepSession[]>("/interview-prep");
  },
};
