# CareerPilot 2.0

CareerPilot 2.0 is a full-stack AI career assistant that helps candidates analyze their resume against a target job description, identify skill gaps, generate strictly evidence-grounded resume improvements with human-in-the-loop approval, and prepare for tailored technical, project, behavioral, and gap-focused interviews.

---

## Project Overview

1. **Authentication & Isolation:** Argon2 password hashing, JWT authentication (`iss`/`aud`/`exp`/`jti`), and per-user data ownership checks across every resource.
2. **Deterministic Resume Processing:** Validated PDF/DOCX uploads (extension, MIME, magic-byte, and 5 MB size guard), text extraction, original file metadata + SHA-256 checksum storage, and deterministic candidate profile parsing (`education`, `experience`, `projects`, `skills`, `achievements`, `certifications`).
3. **Resume & Job Analysis Agent:** Structured LLM requirement extraction paired with deterministic skill normalization, alias matching, and an explainable weighted score breakdown.
4. **Evidence-Grounded Resume Optimization Agent:** PostgreSQL + `pgvector` RAG indexing/retrieval (`HNSW` cosine index) paired with a deterministic `EvidenceValidator` that rejects unsupported technologies or fabricated numeric metrics before human approval (`Accept` / `Reject` / `Accept All` -> new `ResumeVersion`).
5. **Interview Preparation Agent & LangGraph Supervisor:** Generates Technical, Project-Based, Behavioral, and Missing-Skill interview questions and coordinates the end-to-end pipeline via a LangGraph supervisor with bounded retries and infinite-loop prevention.

---

## Architecture

```text
+-------------------------------------------------------------------+
|               Frontend (Next.js 15 + React + TS)                  |
|  Login/Register | Dashboard | Upload | Analysis | Match | Opt |   |
|  Interview Prep | Resume Versions                                 |
+---------------------------------+---------------------------------+
                                  | /api/v1/[...path] runtime proxy
                                  v
+-------------------------------------------------------------------+
|                  Backend API (FastAPI + Pydantic)                 |
|  Request IDs | Security Headers | Sliding-Window Rate Limiter     |
|  JWT Auth    | Centralized Error Handling | Structured JSON Logs  |
+---------+-----------------------------------------+---------------+
          |                                         |
          v                                         v
+-----------------------------------+   +---------------------------+
|   LangGraph Supervisor & Agents   |   |  PostgreSQL 16 + pgvector |
|  1. Resume & Job Analysis Agent   |   |  - users, resumes,        |
|  2. Resume Optimization Agent     |   |    resume_versions        |
|     (+ Deterministic Validator)   |   |  - resume_chunks (VECTOR) |
|  3. Interview Preparation Agent   |   |  - jobs, job_matches      |
+-----------------+-----------------+   |  - resume_optimizations,  |
                  |                     |    optimization_changes   |
                  v                     |  - interview_prep_sessions|
        +--------------------+          |  - ai_usage_logs          |
        | OpenAI-Compatible  |          +---------------------------+
        | LLM & Embeddings   |          |  Redis (Rate Limiting)    |
        +--------------------+          +---------------------------+
```

---

## Agent Workflow

The LangGraph supervisor ([career_pilot_graph.py](backend/app/workflows/career_pilot_graph.py)) orchestrates only the **3 domain agents** across 5 stages:

```text
Resume (structured profile + raw text)
   ↓
Resume & Job Analysis  [Agent 1: ResumeJobAnalysisAgent]
   ↓
Skill Gap Analysis     [Deterministic gap categorization & prioritization]
   ↓
Resume Optimization    [pgvector RAG + Agent 2: ResumeOptimizationAgent + EvidenceValidator]
   ↓
Interview Preparation  [Agent 3: InterviewPrepAgent]
```

- **Shared State:** `CareerPilotState` persists intermediate artifacts, DB IDs, `retry_counts`, and an execution trace (`WorkflowStepLog`).
- **Reliability Guards:** Bounded per-step retries (`max_retries_per_step`), `max_steps` + LangGraph `recursion_limit` infinite-loop guard, LLM HTTP timeouts/backoff, and corrective JSON schema retries.
- **Cost & Usage Observability:** Token consumption (`prompt_tokens`, `completion_tokens`, `total_tokens`) and estimated USD costs are captured per AI call and persisted to `ai_usage_logs` (`GET /api/v1/usage/summary`).

---

## Tech Stack

- **Frontend:** Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS, TanStack Query v5, Lucide Icons
- **Backend:** Python, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, PyJWT, `pwdlib[argon2]`, `pypdf`, `python-docx`, `httpx`
- **AI / Orchestration:** OpenAI-compatible Chat Completions & Embeddings, LangGraph, `pgvector`
- **Data & Infrastructure:** PostgreSQL 16 + `pgvector` (`HNSW` cosine index), Redis 7 (rate limiting), Docker & Docker Compose

---

## Setup Instructions

### Option A: Docker Compose (Recommended)

1. Copy environment variables or export required secrets:
   ```bash
   export JWT_SECRET_KEY="$(openssl rand -hex 32)"
   export LLM_API_KEY="your-openai-compatible-api-key"
   ```
2. Build and start PostgreSQL (`pgvector`), Redis, FastAPI backend (runs `alembic upgrade head` automatically), and Next.js frontend:
   ```bash
   docker compose up --build
   ```
3. Open `http://localhost:3000`.

### Option B: Local Development

#### Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env   # Configure DATABASE_URL (PostgreSQL + pgvector) and LLM_API_KEY
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

#### Frontend
```powershell
cd frontend
npm install
cp .env.local.example .env.local
npm run dev
```

#### Run Backend Tests
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

---

## Environment Variables

### Backend (`backend/.env.example`)
| Variable | Description | Default |
| :--- | :--- | :--- |
| `ENVIRONMENT` | `development` or `production` (enforces strong JWT + explicit CORS in prod) | `development` |
| `DEBUG` | Enable debug mode | `true` |
| `LOG_LEVEL` | Logging level (`INFO`, `WARNING`, `ERROR`) | `INFO` |
| `LOG_FORMAT` | `text` (dev) or `json` (production structured logs) | `text` |
| `ENABLE_API_DOCS` | Enable `/docs`, `/redoc`, `/openapi.json` (disabled in prod unless `DEBUG=true`) | `true` |
| `DATABASE_URL` | PostgreSQL SQLAlchemy URL (`postgresql+psycopg://...`) | Local Postgres URL |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` | SQLAlchemy connection pool sizing | `10` / `20` |
| `JWT_SECRET_KEY` | Signing secret (minimum 32 chars required in `production`) | Dev placeholder |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | JWT access token TTL in minutes | `60` |
| `CORS_ORIGINS` | JSON array of allowed origins (no `*` allowed in `production`) | `["http://localhost:3000"]` |
| `RATE_LIMIT_ENABLED` | Enable sliding-window rate limiting | `true` |
| `RATE_LIMIT_REQUESTS_PER_MINUTE` | General endpoint limit per IP | `120` |
| `RATE_LIMIT_AI_REQUESTS_PER_MINUTE` | Auth & AI endpoint limit per IP | `20` |
| `REDIS_URL` | Redis URL for distributed rate limiting (optional in dev) | `""` |
| `MAX_RESUME_FILE_SIZE_BYTES` | Maximum upload size (bytes) | `5242880` (5 MB) |
| `LLM_API_KEY` | API key for Gemini / LLM provider (or set `GEMINI_API_KEY`) | `""` |
| `LLM_BASE_URL` | OpenAI-compatible base URL | `https://generativelanguage.googleapis.com/v1beta/openai` |
| `LLM_MODEL` | Chat completion model ID | `gemini-3.5-flash-lite` |
| `LLM_TIMEOUT_SECONDS` | Per-request LLM HTTP timeout | `30.0` |
| `LLM_MAX_RETRIES` | Bounded retries on transient HTTP/network errors | `2` |
| `EMBEDDING_MODEL` | Embedding model ID (`1536` dims) | `gemini-embedding-001` |

### Frontend (`frontend/.env.local.example`)
| Variable | Description | Default |
| :--- | :--- | :--- |
| `NEXT_PUBLIC_API_BASE_URL` | Client API prefix | `/api/v1` |
| `BACKEND_INTERNAL_URL` | Backend base URL used by Next.js runtime proxy | `http://127.0.0.1:8000` |

---

## API Documentation

Interactive Swagger/OpenAPI docs are available in development at `GET /docs` and `GET /openapi.json`.

- **Health:** `GET /health`, `GET /health/db`
- **Auth:** `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `POST /api/v1/auth/token`, `GET /api/v1/auth/me`
- **Users:** `GET /api/v1/users`, `GET/PATCH/DELETE /api/v1/users/{user_id}`
- **Resumes & Versions:** `POST /api/v1/resumes/upload`, `POST/GET /api/v1/resumes`, `GET /api/v1/resumes/{id}/profile`, `POST /api/v1/resumes/{id}/index`, `GET/POST /api/v1/resumes/{id}/versions`
- **Jobs & Matches:** `GET/POST /api/v1/jobs`, `GET/POST /api/v1/job-matches`
- **Agent 1 (Analysis):** `POST /api/v1/analysis/resume-job`
- **Agent 2 (Optimization):** `POST /api/v1/optimization/run`, `GET /api/v1/optimization`, `POST .../changes/{change_id}/accept`, `POST .../changes/{change_id}/reject`, `POST .../accept-all`, `POST .../apply`
- **Agent 3 (Interview Prep):** `POST /api/v1/interview-prep/generate`, `GET /api/v1/interview-prep`
- **LangGraph Workflow:** `POST /api/v1/workflows/career-pilot/run`
- **AI Usage & Cost:** `GET /api/v1/usage/summary`

---

## Cloud Deployment Configurations

- **Render Blueprint ([render.yaml](render.yaml)):** Provisions managed PostgreSQL, Redis, FastAPI Docker web service, and Next.js Docker web service. Note: enable the `vector` extension on the managed PostgreSQL database before first migration if the provider does not auto-enable it (`CREATE EXTENSION IF NOT EXISTS vector;`).
- **Vercel Frontend ([frontend/vercel.json](frontend/vercel.json)):** Deploys `frontend/` independently; set `BACKEND_INTERNAL_URL` in Vercel environment variables to your deployed backend HTTPS URL and add your Vercel domain to backend `CORS_ORIGINS`.

## Deployment URL

> **Not yet deployed:** Cloud CLI tools (`vercel`, `render`, `railway`, `flyctl`, `docker`) and cloud credentials were not present in the build environment. Deploy using `render.yaml` / `docker-compose.yml` / `frontend/vercel.json` and update this section with your live URL.

## Screenshots

> **Pending live browser capture:** Add screenshots of Dashboard, Job Match Skill Gaps, Evidence-Validated Optimization Diffs, and Interview Preparation after deploying to your live environment.

---

## Limitations & Future Improvements

- **Limitations:**
  - Deterministic resume parsing relies on standard section headings; scanned image-only PDFs without embedded text are rejected.
  - Uploaded resume files are stored on local disk (`UPLOAD_DIR`) unless paired with a persistent volume or object storage (S3/R2).
  - Rate limiting uses Redis when `REDIS_URL` is configured, falling back to single-process in-memory buckets in local dev.
- **Future Improvements:**
  - Object storage (`S3`/`GCS`) for uploaded resume files across ephemeral container instances.
  - LLM-assisted OCR / structured fallback for non-standard or scanned PDF layouts.
  - PDF/DOCX export of accepted `ResumeVersion` snapshots and interactive answer evaluation for interview practice.
