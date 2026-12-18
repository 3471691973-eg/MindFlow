from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class LLMMessage:
    role: str
    content: str


@dataclass(frozen=True)
class LLMResponse:
    content: str
    model: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    finish_reason: str | None = None


class LLMError(Exception):
    code = "AI_UPSTREAM_ERROR"
    status = 502
    retryable = False

    def __init__(self, message: str = "AI 服务异常", *, details=None):
        self.message = message
        self.details = details
        super().__init__(message)


class LLMConfigurationError(LLMError):
    code = "AI_CONFIGURATION_ERROR"
    status = 503


class LLMTimeoutError(LLMError):
    code = "AI_TIMEOUT"
    status = 504
    retryable = True


class LLMUpstreamError(LLMError):
    code = "AI_UPSTREAM_ERROR"
    status = 502
    retryable = True


class LLMUpstreamRateLimited(LLMUpstreamError):
    code = "AI_UPSTREAM_RATE_LIMITED"
    status = 429


class LLMEmptyResponse(LLMError):
    code = "AI_EMPTY_RESPONSE"
    status = 422


class LLMOutputInvalid(LLMError):
    code = "AI_OUTPUT_INVALID"
    status = 422


class LLMContextError(LLMError):
    code = "AI_CONTEXT_TOO_LARGE"
    status = 400


class LLMQuotaExceeded(LLMError):
    code = "AI_QUOTA_EXCEEDED"
    status = 429


class LLMClient(Protocol):
    def chat(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        json_mode: bool = False,
    ) -> LLMResponse:
        ...
