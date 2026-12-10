"""Minimal LLM client with structured Pydantic output and bounded safe retries."""

import json
import re
import time
from typing import Any, Dict, List, Protocol, Type, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.core.ai_usage import record_usage_event
from app.core.config import Settings, get_settings
from app.core.exceptions import ExternalServiceError, ServiceUnavailableError
from app.core.logging import get_logger

logger = get_logger(__name__)

SchemaT = TypeVar("SchemaT", bound=BaseModel)

_RETRYABLE_STATUS_CODES = {408, 429, 500, 502, 503, 504}
_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


class LLMClient(Protocol):
    """Protocol implemented by live and mock LLM clients."""

    def generate_text(self, system_prompt: str, user_prompt: str) -> str:
        """Execute a basic chat completion call and return raw text."""

    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_model: Type[SchemaT],
    ) -> SchemaT:
        """Execute an LLM call and return a validated Pydantic model instance."""


def _strip_json_fences(raw_text: str) -> str:
    """Remove optional ```json ... ``` markdown wrappers around JSON responses."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = _CODE_FENCE_RE.sub("", cleaned).strip()
    return cleaned


class OpenAICompatibleLLMClient:
    """Lightweight OpenAI-compatible Chat Completions client via httpx."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def _ensure_configured(self) -> None:
        if not self.settings.LLM_API_KEY:
            raise ServiceUnavailableError(
                "LLM_API_KEY is not configured. Set it in backend/.env to run AI analysis."
            )

    def _post_chat_completion(
        self,
        messages: List[Dict[str, str]],
        json_mode: bool = False,
    ) -> str:
        """Perform a bounded-retry HTTP POST to the Chat Completions endpoint."""
        self._ensure_configured()

        url = f"{self.settings.LLM_BASE_URL.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.settings.LLM_API_KEY}",
            "Content-Type": "application/json",
        }
        payload: Dict[str, Any] = {
            "model": self.settings.LLM_MODEL,
            "messages": messages,
            "temperature": self.settings.LLM_TEMPERATURE,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        max_attempts = max(1, self.settings.LLM_MAX_RETRIES + 1)
        last_error: Exception | None = None

        for attempt in range(1, max_attempts + 1):
            try:
                with httpx.Client(timeout=self.settings.LLM_TIMEOUT_SECONDS) as client:
                    response = client.post(url, headers=headers, json=payload)

                if response.status_code in _RETRYABLE_STATUS_CODES:
                    logger.warning(
                        "Retryable LLM HTTP %s on attempt %d/%d",
                        response.status_code,
                        attempt,
                        max_attempts,
                    )
                    if attempt < max_attempts:
                        time.sleep(0.5 * (2 ** (attempt - 1)))
                        continue
                    raise ExternalServiceError(
                        f"LLM provider returned HTTP {response.status_code} after {max_attempts} attempts."
                    )

                if response.status_code >= 400:
                    raise ExternalServiceError(
                        f"LLM provider rejected request with HTTP {response.status_code}."
                    )

                body = response.json()
                usage = body.get("usage") or {}
                if usage:
                    record_usage_event(
                        model=body.get("model") or self.settings.LLM_MODEL,
                        call_type="chat",
                        prompt_tokens=int(usage.get("prompt_tokens", 0)),
                        completion_tokens=int(usage.get("completion_tokens", 0)),
                        total_tokens=int(
                            usage.get(
                                "total_tokens",
                                int(usage.get("prompt_tokens", 0))
                                + int(usage.get("completion_tokens", 0)),
                            )
                        ),
                    )
                content = body["choices"][0]["message"]["content"]
                if not isinstance(content, str) or not content.strip():
                    raise ExternalServiceError("LLM provider returned empty content.")
                return content

            except (httpx.TimeoutException, httpx.ConnectError) as exc:
                last_error = exc
                logger.warning(
                    "Transient LLM network error (%s) on attempt %d/%d",
                    type(exc).__name__,
                    attempt,
                    max_attempts,
                )
                if attempt < max_attempts:
                    time.sleep(0.5 * (2 ** (attempt - 1)))
                    continue
            except (KeyError, IndexError, TypeError, ValueError) as exc:
                raise ExternalServiceError(
                    "Unexpected response format from LLM provider."
                ) from exc

        raise ExternalServiceError(
            "Failed to reach LLM provider after bounded retries."
        ) from last_error

    def generate_text(self, system_prompt: str, user_prompt: str) -> str:
        """Basic LLM chat call returning plain text."""
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        return self._post_chat_completion(messages, json_mode=False)

    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_model: Type[SchemaT],
    ) -> SchemaT:
        """Request JSON output from the LLM and validate against response_model."""
        schema_json = json.dumps(response_model.model_json_schema(), indent=2)
        structured_system_prompt = (
            f"{system_prompt}\n\n"
            "You MUST respond with a single valid JSON object matching this JSON Schema "
            "(no extra prose, no markdown fences):\n"
            f"{schema_json}"
        )

        messages: List[Dict[str, str]] = [
            {"role": "system", "content": structured_system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        max_validation_attempts = 2
        for attempt in range(1, max_validation_attempts + 1):
            raw_output = self._post_chat_completion(messages, json_mode=True)
            cleaned = _strip_json_fences(raw_output)
            try:
                return response_model.model_validate_json(cleaned)
            except ValidationError as exc:
                logger.warning(
                    "Invalid structured LLM output for %s (attempt %d/%d): %s",
                    response_model.__name__,
                    attempt,
                    max_validation_attempts,
                    exc.errors(),
                )
                if attempt >= max_validation_attempts:
                    raise ExternalServiceError(
                        f"LLM returned invalid structured output for {response_model.__name__}.",
                        details=exc.errors(),
                    ) from exc

                # Corrective retry: feed exact validation feedback back to the model
                messages.append({"role": "assistant", "content": raw_output})
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            "Your JSON failed schema validation with these errors:\n"
                            f"{exc.json()}\n"
                            "Return ONLY the corrected valid JSON object."
                        ),
                    }
                )

        raise ExternalServiceError("Structured LLM generation failed.")


class EmbeddingClient(Protocol):
    """Protocol implemented by live and mock embedding generators."""

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """Generate one embedding vector per input text."""


class OpenAICompatibleEmbeddingClient:
    """Lightweight OpenAI-compatible Embeddings API client via httpx."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """Call /embeddings in a single batch with bounded safe retries."""
        if not texts:
            return []

        api_key = self.settings.EMBEDDING_API_KEY or self.settings.LLM_API_KEY
        if not api_key:
            raise ServiceUnavailableError(
                "EMBEDDING_API_KEY (or LLM_API_KEY) is not configured for vector embeddings."
            )

        base_url = (
            self.settings.EMBEDDING_BASE_URL or self.settings.LLM_BASE_URL
        ).rstrip("/")
        url = f"{base_url}/embeddings"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        payload: Dict[str, Any] = {
            "model": self.settings.EMBEDDING_MODEL,
            "input": texts,
            "dimensions": self.settings.EMBEDDING_DIMENSIONS,
        }

        max_attempts = max(1, self.settings.LLM_MAX_RETRIES + 1)
        last_error: Exception | None = None

        for attempt in range(1, max_attempts + 1):
            try:
                with httpx.Client(timeout=self.settings.LLM_TIMEOUT_SECONDS) as client:
                    response = client.post(url, headers=headers, json=payload)

                if response.status_code in _RETRYABLE_STATUS_CODES:
                    if attempt < max_attempts:
                        time.sleep(0.5 * (2 ** (attempt - 1)))
                        continue
                    raise ExternalServiceError(
                        f"Embedding provider returned HTTP {response.status_code}."
                    )

                if response.status_code >= 400:
                    raise ExternalServiceError(
                        f"Embedding provider rejected request with HTTP {response.status_code}."
                    )

                resp_json = response.json()
                usage = resp_json.get("usage") or {}
                if usage:
                    prompt_tokens = int(usage.get("prompt_tokens", 0))
                    total_tokens = int(usage.get("total_tokens", prompt_tokens))
                else:
                    # Gemini's OpenAI-compat /embeddings omits usage; estimate ~4 chars/token
                    prompt_tokens = max(1, sum(len(t) for t in texts) // 4)
                    total_tokens = prompt_tokens
                record_usage_event(
                    model=resp_json.get("model") or self.settings.EMBEDDING_MODEL,
                    call_type="embedding",
                    prompt_tokens=prompt_tokens,
                    completion_tokens=0,
                    total_tokens=total_tokens,
                )
                data = resp_json["data"]
                data_sorted = [
                    item
                    for _, item in sorted(
                        enumerate(data),
                        key=lambda pair: pair[1].get("index", pair[0]),
                    )
                ]
                return [list(item["embedding"]) for item in data_sorted]
            except (httpx.TimeoutException, httpx.ConnectError) as exc:
                last_error = exc
                if attempt < max_attempts:
                    time.sleep(0.5 * (2 ** (attempt - 1)))
                    continue
            except (KeyError, IndexError, TypeError, ValueError) as exc:
                raise ExternalServiceError(
                    "Unexpected response format from embedding provider."
                ) from exc

        raise ExternalServiceError(
            "Failed to generate embeddings after bounded retries."
        ) from last_error
