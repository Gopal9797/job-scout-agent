"""Thin wrapper around the official Google GenAI (Gemini) SDK."""

from __future__ import annotations

import json
import logging
import os
import re
import time
from typing import Any

logger = logging.getLogger(__name__)

_TRANSIENT_CODES = {429, 500, 502, 503, 504}
_MAX_ATTEMPTS = 4  # waits 5s, 10s, 20s between attempts


def _extract_json(text: str) -> dict[str, Any]:
    """Parse JSON from a model response, tolerating markdown code fences."""
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if fence:
        cleaned = fence.group(1).strip()
    return json.loads(cleaned)


class GeminiClient:
    def __init__(self, model: str | None = None, temperature: float = 0.2) -> None:
        self.api_key = os.getenv("GEMINI_API_KEY", "").strip()
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY environment variable is not set.")
        self.model = (
            os.getenv("GEMINI_MODEL", "").strip() or model or "gemini-3.5-flash-lite"
        )
        self.temperature = temperature

        from google import genai  # imported lazily so dry-run & unit tests work without SDK calls

        self._client = genai.Client(api_key=self.api_key)

    def generate_json(self, prompt: str) -> dict[str, Any]:
        from google.genai import types

        delay = 5.0
        for attempt in range(1, _MAX_ATTEMPTS + 1):
            try:
                response = self._client.models.generate_content(
                    model=self.model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=self.temperature,
                        response_mime_type="application/json",
                    ),
                )
                text = getattr(response, "text", "") or ""
                return _extract_json(text)
            except Exception as exc:  # noqa: BLE001
                code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
                transient = code in _TRANSIENT_CODES or isinstance(exc, json.JSONDecodeError)
                if not transient or attempt == _MAX_ATTEMPTS:
                    raise
                logger.warning(
                    "Gemini transient error (%s), retry %d/%d in %.0fs",
                    code or type(exc).__name__, attempt, _MAX_ATTEMPTS - 1, delay,
                )
                time.sleep(delay)
                delay *= 2
        raise RuntimeError("unreachable")
