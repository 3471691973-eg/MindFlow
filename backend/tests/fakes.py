from __future__ import annotations

from apps.ai.llm.base import LLMResponse


class FakeLLMClient:
    def __init__(self, responses=None, error=None):
        self.responses = list(responses or [])
        self.error = error
        self.calls = []

    def chat(self, messages, *, temperature=None, max_tokens=None):
        self.calls.append(
            {
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
        )
        if self.error:
            raise self.error
        content = self.responses.pop(0) if self.responses else "这是一条测试回复。"
        return LLMResponse(
            content=content,
            model="fake-model",
            prompt_tokens=10,
            completion_tokens=5,
            total_tokens=15,
        )
