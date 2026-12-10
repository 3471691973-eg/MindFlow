from django.conf import settings

from .base import LLMClient, LLMConfigurationError
from .deepseek import DeepSeekClient


def get_llm_client() -> LLMClient:
    provider = (settings.AI_PROVIDER or "deepseek").strip().lower()
    if provider != "deepseek":
        raise LLMConfigurationError(f"不支持的 AI provider：{provider}")
    return DeepSeekClient()
