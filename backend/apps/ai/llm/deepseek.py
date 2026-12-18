from __future__ import annotations

import json
import logging
import socket
import time
import urllib.error
import urllib.request

from django.conf import settings

from .base import (
    LLMConfigurationError,
    LLMEmptyResponse,
    LLMMessage,
    LLMOutputInvalid,
    LLMQuotaExceeded,
    LLMResponse,
    LLMTimeoutError,
    LLMUpstreamError,
    LLMUpstreamRateLimited,
)

logger = logging.getLogger(__name__)


class DeepSeekClient:
    """Minimal DeepSeek OpenAI-compatible client using the Python stdlib."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: int | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
        max_retries: int = 2,
    ) -> None:
        self.api_key = api_key if api_key is not None else settings.DEEPSEEK_API_KEY
        self.base_url = (base_url or settings.DEEPSEEK_BASE_URL).rstrip("/")
        self.model = model or settings.DEEPSEEK_MODEL
        self.timeout = timeout if timeout is not None else settings.AI_TIMEOUT
        self.max_tokens = max_tokens if max_tokens is not None else settings.AI_MAX_TOKENS
        self.temperature = (
            temperature if temperature is not None else settings.AI_TEMPERATURE
        )
        self.max_retries = max(0, max_retries)

    @property
    def endpoint(self) -> str:
        return f"{self.base_url}/chat/completions"

    def chat(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        json_mode: bool = False,
    ) -> LLMResponse:
        if not self.api_key:
            raise LLMConfigurationError(
                "AI 服务尚未配置（缺少 DEEPSEEK_API_KEY），请先在服务端配置密钥。"
            )

        payload = {
            "model": self.model,
            "messages": [
                {"role": message.role, "content": message.content}
                for message in messages
            ],
            "temperature": self.temperature if temperature is None else temperature,
            "max_tokens": self.max_tokens if max_tokens is None else max_tokens,
            "stream": False,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")

        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            started = time.monotonic()
            try:
                response = self._request(body)
                elapsed = round((time.monotonic() - started) * 1000)
                logger.info(
                    "llm_request model=%s status=ok elapsed_ms=%s prompt_tokens=%s completion_tokens=%s",
                    self.model,
                    elapsed,
                    response.prompt_tokens,
                    response.completion_tokens,
                )
                return response
            except (LLMConfigurationError, LLMQuotaExceeded):
                raise
            except LLMUpstreamRateLimited as exc:
                last_error = exc
                if attempt >= self.max_retries:
                    break
                time.sleep(0.5 * (attempt + 1))
            except LLMUpstreamError as exc:
                last_error = exc
                if not exc.retryable or attempt >= self.max_retries:
                    break
                time.sleep(0.5 * (attempt + 1))
            except LLMTimeoutError as exc:
                last_error = exc
                if attempt >= self.max_retries:
                    break
                time.sleep(0.5 * (attempt + 1))

        if isinstance(last_error, LLMQuotaExceeded):
            raise last_error
        if isinstance(last_error, LLMUpstreamRateLimited):
            raise last_error
        if isinstance(last_error, LLMTimeoutError):
            raise last_error
        if isinstance(last_error, LLMUpstreamError):
            raise last_error
        raise LLMUpstreamError("AI 服务调用失败，请稍后重试")

    def _request(self, body: bytes) -> LLMResponse:
        request = urllib.request.Request(
            self.endpoint,
            data=body,
            method="POST",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "MindFlow/0.1",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            status = exc.code
            if status in (401, 403):
                raise LLMConfigurationError("AI 服务认证失败，请检查服务端密钥配置。") from exc
            if status == 402:
                raise LLMQuotaExceeded("AI 服务账户余额不足或配额已用尽。") from exc
            if status == 429:
                raise LLMUpstreamRateLimited("AI 服务限流，请稍后重试。") from exc
            if 500 <= status:
                raise LLMUpstreamError("AI 服务暂时不可用，请稍后重试。") from exc
            error = LLMUpstreamError(
                "AI 服务拒绝了请求。", details={"upstream_status": status}
            )
            error.retryable = False
            raise error from exc
        except (TimeoutError, socket.timeout) as exc:
            raise LLMTimeoutError("AI 服务请求超时。") from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, (TimeoutError, socket.timeout)):
                raise LLMTimeoutError("AI 服务请求超时。") from exc
            raise LLMUpstreamError("无法连接 AI 服务。") from exc

        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError, TypeError) as exc:
            raise LLMOutputInvalid("AI 服务返回格式异常。") from exc
        if not isinstance(data, dict):
            raise LLMOutputInvalid("AI 服务返回格式异常。")
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise LLMEmptyResponse("AI 服务未返回 choices，请重试。")
        choice = choices[0]
        if not isinstance(choice, dict):
            raise LLMOutputInvalid("AI 服务返回格式异常。")
        finish_reason = choice.get("finish_reason")
        if finish_reason == "length":
            raise LLMOutputInvalid("AI 输出因长度限制被截断，请减少输入或重试。")
        if finish_reason == "content_filter":
            raise LLMOutputInvalid("AI 输出被内容安全策略过滤。")
        message = choice.get("message")
        if not isinstance(message, dict):
            raise LLMOutputInvalid("AI 服务返回格式异常。")
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            raise LLMEmptyResponse("AI 返回为空，请重试。")

        usage = data.get("usage") or {}
        return LLMResponse(
            content=content.strip(),
            model=str(data.get("model") or self.model),
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
            total_tokens=usage.get("total_tokens"),
            finish_reason=finish_reason,
        )
