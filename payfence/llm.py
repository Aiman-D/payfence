"""One small client for every AI provider that offers an OpenAI-style chat endpoint."""
from __future__ import annotations

import asyncio
import json
import os
import re
from dataclasses import dataclass

import httpx

from .settings import load_env


class LLMError(Exception):
    """The provider failed or answered with something unusable."""

    passing = False  # whether it's worth asking again in a moment


class LLMBusy(LLMError):
    """The provider's rate limit was hit."""

    def __init__(self, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.retry_after = retry_after


@dataclass(frozen=True)
class Provider:
    base_url: str
    key_name: str | None
    model: str
    title: str


PROVIDERS = {
    # One shopping trip takes about five requests. Google's free tier has room for about 500 a day with
    # Flash-Lite and about 20 with the bigger Flash models.
    "gemini": Provider("https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY", "gemini-3.5-flash-lite", "Gemini"),
    "groq": Provider("https://api.groq.com/openai/v1", "GROQ_API_KEY", "openai/gpt-oss-120b", "Groq"),
    "ollama": Provider("http://localhost:11434/v1", None, "qwen3:8b", "Ollama"),
    "custom": Provider("", "LLM_API_KEY", "", "Custom"),
}


class LLM:
    pauses = (1, 3)  # seconds before asking a busy or failing provider again

    def __init__(
        self,
        provider: str,
        model: str | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 45,
    ):
        settings = PROVIDERS[provider]
        self.provider = provider
        self.model = model or settings.model
        self.base_url = (base_url or settings.base_url).rstrip("/")
        self._key = api_key if api_key is not None else os.getenv(settings.key_name or "", "")
        self._transport, self._timeout = transport, timeout
        if not self.model or not self.base_url:
            raise LLMError("Set LLM_BASE_URL and LLM_MODEL to use a custom provider.")

    @classmethod
    def from_env(cls) -> LLM | None:
        """Pick a provider from the environment, or None when no AI key is set."""
        load_env()
        choice = os.getenv("LLM_PROVIDER", "auto").lower()
        model, base = os.getenv("LLM_MODEL") or None, os.getenv("LLM_BASE_URL") or None
        if choice == "off":
            return None
        if choice != "auto":
            return cls(choice, model, base)
        for name in ("gemini", "groq", "custom"):
            if os.getenv(PROVIDERS[name].key_name or ""):
                return cls(name, model, base)
        return None

    @property
    def label(self) -> str:
        return self.model.split("/")[-1]

    async def chat(self, messages: list[dict], tools: list[dict] | None = None) -> dict:
        """Send the conversation and return the assistant's message exactly as the provider sent it.

        Callers must add that message to the conversation unchanged. Gemini 3 and later put a
        thought signature inside each tool call and reject the next request if it is missing.
        """
        body: dict = {"model": self.model, "messages": messages}
        if tools:
            body |= {"tools": tools, "tool_choice": "auto"}
        for pause in (*self.pauses, None):
            try:
                return await self._send(body)
            except LLMError as error:
                if pause is None or not error.passing:
                    raise
                await asyncio.sleep(pause)
        raise AssertionError("not reached")

    async def _send(self, body: dict) -> dict:
        headers = {"Authorization": f"Bearer {self._key}"} if self._key else {}
        try:
            async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
                response = await client.post(f"{self.base_url}/chat/completions", json=body, headers=headers)
        except httpx.HTTPError as error:
            raise LLMError(f"Could not reach {self.provider}: {type(error).__name__}") from error
        if response.status_code == 429:
            busy = LLMBusy(f"{self.provider} rate limit reached: {response.text[:300]}", _seconds(response.headers.get("retry-after")))
            busy.passing = busy.retry_after is None or busy.retry_after <= 5
            raise busy
        if response.status_code >= 400:
            failed = LLMError(f"{self.provider} answered {response.status_code}: {response.text[:300]}")
            failed.passing = response.status_code >= 500
            raise failed
        try:
            return response.json()["choices"][0]["message"]
        except (ValueError, KeyError, IndexError, TypeError) as error:
            raise LLMError(f"{self.provider} sent an unexpected reply") from error


def _seconds(value: str | None) -> float | None:
    try:
        return float(value) if value else None
    except ValueError:
        return None


def json_from(text: str | None) -> dict:
    """Read the first JSON object in a reply, with or without a code fence around it."""
    match = re.search(r"\{.*\}", text or "", re.DOTALL)
    if not match:
        raise LLMError("No JSON in the reply")
    try:
        value = json.loads(match.group())
    except ValueError as error:
        raise LLMError("The reply was not valid JSON") from error
    if not isinstance(value, dict):
        raise LLMError("The reply was not a JSON object")
    return value
