import os
import re
import threading
import time
from pathlib import Path
from typing import Any, TypeVar

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)

# Load backend/.env if present without overriding existing environment variables
_BACKEND_ENV = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(_BACKEND_ENV)
load_dotenv()


class GeminiConfigurationError(RuntimeError):
    """Raised when Gemini API key or configuration is missing."""


class GeminiGenerationError(RuntimeError):
    """Raised when Gemini output is invalid or generation fails."""


class GeminiClient:
    """Thin, injectable wrapper around Google GenAI SDK for structured outputs."""

    def __init__(
        self,
        api_key: str | None = None,
        default_model: str | None = None,
    ) -> None:
        self.api_key = api_key or os.getenv("GEMINI_API_KEY", "").strip()
        self.default_model = (
            default_model or os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
        )
        self._client: genai.Client | None = None
        self._client_lock = threading.Lock()

    def _get_client(self) -> genai.Client:
        if not self.api_key:
            raise GeminiConfigurationError(
                "GEMINI_API_KEY is not configured. Set it in backend/.env or environment."
            )
        if self._client is None:
            with self._client_lock:
                if self._client is None:
                    self._client = genai.Client(
                        api_key=self.api_key,
                        http_options=types.HttpOptions(timeout=90_000),
                    )
        return self._client

    def generate_structured(
        self,
        prompt: str,
        system_instruction: str,
        response_schema: type[T],
        temperature: float = 0.3,
        model: str | None = None,
        max_retries: int = 3,
    ) -> tuple[T, dict[str, Any]]:
        """Call Gemini and parse response directly into a Pydantic model."""
        client = self._get_client()
        target_model = model or self.default_model

        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=temperature,
            response_mime_type="application/json",
            response_schema=response_schema,
        )

        last_err: Exception | None = None
        for attempt in range(max_retries + 1):
            start = time.perf_counter()
            try:
                response = client.models.generate_content(
                    model=target_model,
                    contents=prompt,
                    config=config,
                )
                latency_ms = int((time.perf_counter() - start) * 1000)

                parsed = response.parsed
                if isinstance(parsed, response_schema):
                    result = parsed
                elif response.text:
                    result = response_schema.model_validate_json(response.text)
                else:
                    raise RuntimeError("Gemini returned an empty response")

                return result, {
                    "model_used": target_model,
                    "latency_ms": latency_ms,
                }
            except Exception as exc:
                last_err = exc
                err_str = str(exc).lower()
                is_daily_quota = "perday" in err_str or "per day" in err_str
                is_transient = not is_daily_quota and (
                    "429" in err_str
                    or "resource_exhausted" in err_str
                    or "503" in err_str
                    or "unavailable" in err_str
                    or "504" in err_str
                    or "deadline_exceeded" in err_str
                    or "timeout" in err_str
                    or "timed out" in err_str
                )
                if is_transient and attempt < max_retries:
                    delay = float(2 ** (attempt + 1))
                    m = re.search(r"retry in (\d+(?:\.\d+)?)s", err_str)
                    if m:
                        delay = min(45.0, max(delay, float(m.group(1)) + 1.0))
                    time.sleep(delay)
                    continue
                raise

        raise RuntimeError(f"Gemini request failed: {last_err}")
