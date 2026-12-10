"""Pydantic schemas for AI token usage and cost summaries."""

import uuid
from datetime import datetime
from typing import Dict, List

from pydantic import BaseModel, ConfigDict


class AIUsageLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    operation: str
    model: str
    call_type: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    estimated_cost_usd: float
    created_at: datetime


class AIUsageSummaryResponse(BaseModel):
    total_calls: int
    total_prompt_tokens: int
    total_completion_tokens: int
    total_tokens: int
    total_estimated_cost_usd: float
    by_operation: Dict[str, Dict[str, float | int]]
    recent_logs: List[AIUsageLogRead]
