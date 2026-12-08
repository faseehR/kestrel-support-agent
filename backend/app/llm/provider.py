"""LLM provider adapter.

The rest of the code depends only on the small `LLMProvider` interface below, so the model
vendor can be swapped by changing environment variables (OpenAI, Groq, Google Gemini's
OpenAI-compatible endpoint, OpenRouter, a local Ollama server, ...).

If no LLM_API_KEY is set, `get_llm()` returns None and the agent runs in *offline mode*:
rule-based intent routing + extractive (copy-from-source) answers. Every LLM call is wrapped so
a provider outage degrades to offline behaviour instead of crashing the chat.
"""
import json
import logging
import re
from functools import lru_cache
from typing import Protocol

from app.config import get_settings

logger = logging.getLogger(__name__)


class LLMError(Exception):
    pass


class LLMProvider(Protocol):
    name: str

    def complete(self, system: str, messages: list[dict[str, str]], json_mode: bool = False,
                 max_tokens: int = 500) -> str: ...


class OpenAICompatibleProvider:
    def __init__(self, api_key: str, model: str, base_url: str | None, timeout: float):
        from openai import OpenAI

        self._client = OpenAI(api_key=api_key, base_url=base_url or None, timeout=timeout, max_retries=1)
        self.model = model
        self.name = f"openai-compatible:{model}"

    def complete(self, system: str, messages: list[dict[str, str]], json_mode: bool = False,
                 max_tokens: int = 500) -> str:
        kwargs = {}
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        try:
            response = self._client.chat.completions.create(
                model=self.model,
                messages=[{"role": "system", "content": system}, *messages],
                temperature=0.1,
                max_tokens=max_tokens,
                **kwargs,
            )
        except Exception as exc:  # network, auth, rate limit, bad model name ...
            raise LLMError(f"{type(exc).__name__}: {exc}") from exc
        content = response.choices[0].message.content
        if not content:
            raise LLMError("Empty completion")
        return content.strip()


def parse_json_object(text: str) -> dict:
    """Models sometimes wrap JSON in ``` fences; extract the first {...} object."""
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise LLMError("No JSON object in model output")
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError as exc:
        raise LLMError("Invalid JSON from model") from exc


@lru_cache
def get_llm() -> LLMProvider | None:
    settings = get_settings()
    if not settings.llm_enabled:
        return None
    return OpenAICompatibleProvider(
        api_key=settings.llm_api_key,
        model=settings.llm_model,
        base_url=settings.llm_base_url or None,
        timeout=settings.llm_timeout_seconds,
    )
