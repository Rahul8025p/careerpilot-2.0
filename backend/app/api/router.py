"""Top-level API v1 router aggregator."""

from fastapi import APIRouter

from app.api.routes import (
    analysis,
    auth,
    interview_prep,
    job_matches,
    jobs,
    optimization,
    resumes,
    usage,
    users,
    workflows,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(resumes.router)
api_router.include_router(jobs.router)
api_router.include_router(job_matches.router)
api_router.include_router(analysis.router)
api_router.include_router(optimization.router)
api_router.include_router(interview_prep.router)
api_router.include_router(workflows.router)
api_router.include_router(usage.router)
