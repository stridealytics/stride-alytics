"""A small client for the Gemini API (free tier). Used only by the AI review layer.

Plain ``httpx``, so the scheduler can reuse it. The model gets no tools: it can only return text.
The API key is sent in a header and is never logged.
"""

from __future__ import annotations

import json
import time
from typing import Any, Protocol

import httpx

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_MODEL = "gemini-3.8-flash"
TIMEOUT_SECONDS = 90.0
ATTEMPTS = 3
RETRY_STATUS = (429, 500, 502, 503, 504)


class LLMError(Exception):
    """The model could not be reached or did not return usable JSON."""


class LLM(Protocol):
    model: str

    def complete_json(self, system: str, prompt: str) -> dict[str, Any]: ...


class GeminiLLM:
    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_MODEL,
        *,
        client: httpx.Client | None = None,
        retry_wait: float = 20.0,
    ) -> None:
        self.model = model
        self._key = api_key
        self._client = client or httpx.Client(timeout=TIMEOUT_SECONDS)
        self._retry_wait = retry_wait

    def complete_json(self, system: str, prompt: str) -> dict[str, Any]:
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json"},
        }
        response = self._post(body)
        try:
            candidate = response.json()["candidates"][0]
            reason = candidate.get("finishReason")
            text = "".join(p.get("text", "") for p in candidate["content"]["parts"])
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise LLMError("The AI returned no answer.") from exc
        if reason != "STOP":
            raise LLMError(f"The AI stopped early ({reason}).")
        try:
            parsed = json.loads(text)
        except ValueError as exc:
            raise LLMError("The AI answer was not valid JSON.") from exc
        if not isinstance(parsed, dict):
            raise LLMError("The AI answer was not a JSON object.")
        return parsed

    def _post(self, body: dict[str, Any]) -> httpx.Response:
        url = f"{BASE_URL}/{self.model}:generateContent"
        for attempt in range(1, ATTEMPTS + 1):
            try:
                response = self._client.post(url, json=body, headers={"x-goog-api-key": self._key})
            except httpx.HTTPError as exc:
                if attempt == ATTEMPTS:
                    raise LLMError(f"Could not reach the AI ({type(exc).__name__}).") from exc
            else:
                if response.status_code == 200:
                    return response
                if response.status_code not in RETRY_STATUS or attempt == ATTEMPTS:
                    limit = " The free limit may be used up." if response.status_code == 429 else ""
                    raise LLMError(f"The AI request failed ({response.status_code}).{limit}")
            time.sleep(self._retry_wait * attempt)
        raise LLMError("The AI request failed.")  # not reached; satisfies type checkers
