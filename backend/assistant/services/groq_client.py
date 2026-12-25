"""LLM client for Natt AI: OpenRouter (preferred) or Groq (fallback).

Both providers expose an OpenAI-compatible chat-completions shape, so the
agent loop only ever sees one normalised response object
(``choices[0].message.content`` / ``.tool_calls`` / ``usage``).

Provider selection (deterministic, no model involvement):
- ``OPENROUTER_API_KEY`` set  -> OpenRouter (default model
  ``meta/muse-ember-1.1:free``, override with ``OPENROUTER_MODEL``).
- else ``GROQ_API_KEY`` set   -> Groq SDK (``GROQ_MODEL``).
- else                        -> assistant disabled (503).
"""

import logging
import time
from functools import lru_cache
from types import SimpleNamespace

from django.conf import settings

logger = logging.getLogger(__name__)

RETRYABLE_STATUS = {429, 500, 502, 503, 504}
RETRYABLE_NAMES = {
    "APIConnectionError",
    "APITimeoutError",
    "InternalServerError",
    "RateLimitError",
}

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_OPENROUTER_MODEL = "meta/muse-ember-1.1:free"


class AgentNotConfigured(Exception):
    """Raised when no LLM provider key is configured."""


class AgentError(Exception):
    """A safe, user-facing failure from the model provider."""


def openrouter_key():
    return getattr(settings, "OPENROUTER_API_KEY", "").strip()


def groq_key():
    return getattr(settings, "GROQ_API_KEY", "").strip()


def is_configured():
    return bool(openrouter_key() or groq_key())


def _is_retryable_status(status):
    return status in RETRYABLE_STATUS


def _to_response(payload):
    """Normalise an OpenAI-compatible JSON payload to the agent's shape."""
    choices = []
    for choice in payload.get("choices") or []:
        message = choice.get("message") or {}
        tool_calls = []
        for call in message.get("tool_calls") or []:
            function = call.get("function") or {}
            tool_calls.append(
                SimpleNamespace(
                    id=call.get("id", ""),
                    type=call.get("type", "function"),
                    function=SimpleNamespace(
                        name=function.get("name", ""),
                        arguments=function.get("arguments") or "{}",
                    ),
                )
            )
        choices.append(
            SimpleNamespace(
                message=SimpleNamespace(
                    content=message.get("content") or "",
                    tool_calls=tool_calls or None,
                )
            )
        )
    usage = payload.get("usage") or {}
    return SimpleNamespace(
        choices=choices,
        usage=SimpleNamespace(
            completion_tokens=usage.get("completion_tokens"),
            prompt_tokens=usage.get("prompt_tokens"),
            total_tokens=usage.get("total_tokens"),
        ),
    )


class OpenRouterClient:
    """Thin httpx client for the OpenRouter chat-completions API."""

    def __init__(self, api_key=None):
        self.api_key = api_key or openrouter_key()
        if not self.api_key:
            raise AgentNotConfigured(
                "Natt AI is not configured. Add OPENROUTER_API_KEY to backend/.env."
            )
        config = settings.NATT_AI
        self.model = config["MODEL"]
        self.default_max_tokens = config["MAX_TOKENS"]
        self.temperature = config["TEMPERATURE"]
        self.timeout = config["TIMEOUT_SECONDS"]

    def complete(self, messages, tools=None, tool_choice="auto", max_tokens=None, temperature=None):
        body = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens or self.default_max_tokens,
            "temperature": self.temperature if temperature is None else temperature,
        }
        if tools:
            body["tools"] = tools
            body["tool_choice"] = tool_choice

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "X-Title": "HRMS Natt AI",
        }

        attempts = 3
        last_error = None
        for attempt in range(1, attempts + 1):
            try:
                import httpx

                response = httpx.post(
                    OPENROUTER_URL,
                    json = body,
                    headers = headers,
                    timeout = httpx.Timeout(self.timeout, connect = 5.0),
                )
            except Exception as exc:  # network-level failure: retry like the SDK path
                last_error = exc
                if attempt == attempts:
                    logger.warning("OpenRouter completion failed: %s", exc)
                    raise AgentError(
                        "Natt AI couldn't reach the language model. Please try again in a moment."
                    ) from exc
                time.sleep(0.8 * attempt)
                continue

            if response.status_code == 200:
                try:
                    return _to_response(response.json())
                except (ValueError, AttributeError, TypeError) as exc:
                    logger.warning("OpenRouter returned an unexpected payload")
                    raise AgentError(
                        "Natt AI hit an unexpected error. Please try again."
                    ) from exc

            if _is_retryable_status(response.status_code) and attempt < attempts:
                time.sleep(0.8 * attempt)
                continue

            logger.warning(
                "OpenRouter completion failed: HTTP %s %s",
                response.status_code,
                response.text[:300],
            )
            raise AgentError(
                "Natt AI couldn't reach the language model. Please try again in a moment."
            )

        raise AgentError("Natt AI is temporarily unavailable.")  # pragma: no cover


class GroqClient:
    """Groq SDK client, used only when no OpenRouter key is configured."""

    def __init__(self):
        if not groq_key():
            raise AgentNotConfigured(
                "Natt AI is not configured. Add OPENROUTER_API_KEY or GROQ_API_KEY to backend/.env."
            )
        try:
            from groq import Groq
        except ImportError as exc:  # pragma: no cover - dependency guard
            raise AgentNotConfigured(
                "The Groq SDK is not installed. Run pip install -r requirements.txt."
            ) from exc

        config = settings.NATT_AI
        self.model = config.get("GROQ_MODEL") or config["MODEL"]
        self.default_max_tokens = config["MAX_TOKENS"]
        self.temperature = config["TEMPERATURE"]
        self._client = Groq(api_key=groq_key(), timeout=config["TIMEOUT_SECONDS"])

    def complete(self, messages, tools=None, tool_choice="auto", max_tokens=None, temperature=None):
        kwargs = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens or self.default_max_tokens,
            "temperature": self.temperature if temperature is None else temperature,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = tool_choice

        attempts = 3
        for attempt in range(1, attempts + 1):
            try:
                return self._client.chat.completions.create(**kwargs)
            except Exception as exc:  # provider errors are retried selectively
                if not self._is_retryable(exc) or attempt == attempts:
                    logger.warning("Groq completion failed: %s", exc)
                    raise AgentError(
                        "Natt AI couldn't reach the language model. Please try again in a moment."
                    ) from exc
                time.sleep(0.8 * attempt)

        raise AgentError("Natt AI is temporarily unavailable.")  # pragma: no cover

    @staticmethod
    def _is_retryable(exc):
        status = getattr(exc, "status_code", None)
        return status in RETRYABLE_STATUS or exc.__class__.__name__ in RETRYABLE_NAMES


class FallbackClient:
    """Tries the primary client and falls back to a secondary provider on error."""

    def __init__(self, primary, fallback):
        self.primary = primary
        self.fallback = fallback
        self.model = getattr(primary, "model", "")

    def complete(self, messages, tools=None, tool_choice="auto", max_tokens=None, temperature=None):
        try:
            return self.primary.complete(
                messages,
                tools=tools,
                tool_choice=tool_choice,
                max_tokens=max_tokens,
                temperature=temperature,
            )
        except AgentError as exc:
            logger.warning("Primary Natt AI provider failed, falling back to Groq: %s", exc)
            return self.fallback.complete(
                messages,
                tools=tools,
                tool_choice=tool_choice,
                max_tokens=max_tokens,
                temperature=temperature,
            )


@lru_cache(maxsize=1)
def get_groq_client():
    """Return the configured provider client (OpenRouter preferred, Groq fallback)."""
    if openrouter_key() and groq_key():
        return FallbackClient(OpenRouterClient(), GroqClient())
    if openrouter_key():
        return OpenRouterClient()
    if groq_key():
        return GroqClient()
    raise AgentNotConfigured(
        "Natt AI is not configured. Add OPENROUTER_API_KEY or GROQ_API_KEY to backend/.env."
    )


# Backwards-friendly alias.
get_client = get_groq_client
