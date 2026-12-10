"""Protected endpoints for viewing AI token usage and estimated costs."""

import uuid
from collections import defaultdict
from typing import List

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.ai_usage import UsageEvent
from app.core.database import get_db
from app.models.ai_usage import AIUsageLog
from app.models.user import User
from app.schemas.common import ErrorResponse
from app.schemas.usage import AIUsageLogRead, AIUsageSummaryResponse

router = APIRouter(prefix="/usage", tags=["AI Usage"])


def persist_usage_events(
    db: Session,
    *,
    user_id: uuid.UUID,
    operation: str,
    events: List[UsageEvent],
) -> None:
    """Persist captured UsageEvent entries to ai_usage_logs."""
    if not events:
        return
    for ev in events:
        db.add(
            AIUsageLog(
                user_id=user_id,
                operation=operation,
                model=ev.model,
                call_type=ev.call_type,
                prompt_tokens=ev.prompt_tokens,
                completion_tokens=ev.completion_tokens,
                total_tokens=ev.total_tokens,
                estimated_cost_usd=ev.estimated_cost_usd,
            )
        )
    db.commit()


@router.get(
    "/summary",
    response_model=AIUsageSummaryResponse,
    responses={401: {"model": ErrorResponse}},
    summary="Get token usage and estimated AI cost summary",
)
def get_usage_summary(
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AIUsageSummaryResponse:
    """Return cumulative token consumption and estimated USD cost for the authenticated user."""
    logs = list(
        db.scalars(
            select(AIUsageLog)
            .where(AIUsageLog.user_id == current_user.id)
            .order_by(AIUsageLog.created_at.desc())
        ).all()
    )

    by_op: dict[str, dict[str, float | int]] = defaultdict(
        lambda: {"calls": 0, "total_tokens": 0, "estimated_cost_usd": 0.0}
    )
    total_prompt = 0
    total_completion = 0
    total_tokens = 0
    total_cost = 0.0

    for entry in logs:
        total_prompt += entry.prompt_tokens
        total_completion += entry.completion_tokens
        total_tokens += entry.total_tokens
        total_cost += entry.estimated_cost_usd
        bucket = by_op[entry.operation]
        bucket["calls"] = int(bucket["calls"]) + 1
        bucket["total_tokens"] = int(bucket["total_tokens"]) + entry.total_tokens
        bucket["estimated_cost_usd"] = round(
            float(bucket["estimated_cost_usd"]) + entry.estimated_cost_usd, 8
        )

    return AIUsageSummaryResponse(
        total_calls=len(logs),
        total_prompt_tokens=total_prompt,
        total_completion_tokens=total_completion,
        total_tokens=total_tokens,
        total_estimated_cost_usd=round(total_cost, 8),
        by_operation=dict(by_op),
        recent_logs=[AIUsageLogRead.model_validate(item) for item in logs[:limit]],
    )
