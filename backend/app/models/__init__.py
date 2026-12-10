"""Expose all SQLAlchemy models so Alembic autogenerate discovers them."""

from app.models.ai_usage import AIUsageLog
from app.models.interview_prep import InterviewPrepSession
from app.models.job import Job
from app.models.job_match import JobMatch
from app.models.optimization import OptimizationChange, ResumeOptimization
from app.models.resume import Resume, ResumeVersion
from app.models.resume_chunk import ResumeChunk
from app.models.user import User

__all__ = [
    "User",
    "Resume",
    "ResumeVersion",
    "ResumeChunk",
    "Job",
    "JobMatch",
    "ResumeOptimization",
    "OptimizationChange",
    "InterviewPrepSession",
    "AIUsageLog",
]
