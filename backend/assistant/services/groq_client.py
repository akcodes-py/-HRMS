"""Thin, testable wrapper around the Groq chat-completions API."""

import logging
import time
from functools import lru_cache

from django.conf import settings

logger = logging.getLogger(__name__)

RETRYABLE_STATUS = {429, 500, 502, 503, 504}
RETRYABLE_NAMES = {
    "APIConnectionError",
    "APITimeoutError",
    "InternalServerError",
    "RateLimitError",
}


class AgentNotConfigured(Exception):
    """Raised when the Groq key or SDK is missing."""


class AgentError(Exception):
    """A safe, user-facing failure from the model provider."""


def is_configured():
    return bool(getattr(settings, "GROQ_API_KEY", "").strip())


class GroqClient:
    def __init__(self):
        if not is_configured():
            raise AgentNotConfigured(
                "Natt AI is not configured. Add GROQ_API_KEY to backend/.env."
            )
        try:
            from groq import Groq
        except ImportError as exc:  # pragma: no cover - dependency guard
            raise AgentNotConfigured(
                "The Groq SDK is not installed. Run pip install -r requirements.txt."
            ) from exc

        config = settings.NATT_AI
        self.model = config["MODEL"]
        self.default_max_tokens = config["MAX_TOKENS"]
        self.temperature = config["TEMPERATURE"]
        self._client = Groq(api_key=settings.GROQ_API_KEY, timeout=config["TIMEOUT_SECONDS"])

    def complete(
        self,
        messages,
        tools=None,
        tool_choice="auto",
        max_tokens=None,
        temperature=None,
    ):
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


@lru_cache(maxsize=1)
def get_groq_client():
    return GroqClient()
