"""A small client for the Gemini API (free tier). Used only by the AI review layer.

Plain ``httpx``, so the scheduler can reuse it. The model gets no tools: it can only return text.
The API key is sent in a header and is never logged.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any, Protocol

import httpx

log = logging.getLogger(__name__)

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_MODEL = "gemini-3.8-flash"
TIMEOUT_SECONDS = 90.0
ATTEMPTS = 3
RETRY_STATUS = (429, 500, 502, 503, 504)
# Still refused after the waits, so asking again soon is no use. The run stops on this message.
QUOTA_MESSAGE = "The AI request failed (429). The free limit may be used up."


class LLMError(Exception):
    """The model could not be reached or did not return usable JSON."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class LLM(Protocol):
    model: str

    def complete_json(
        self, system: str, prompt: str, schema: dict[str, Any] | None = None
    ) -> dict[str, Any]: ...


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

    def complete_json(
        self, system: str, prompt: str, schema: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json"},
        }
        if schema is None:
            response = self._post(body)
        else:
            shaped = {"text": {"mimeType": "APPLICATION_JSON", "schema": schema}}
            try:
                response = self._post({**body, "generationConfig": {"responseFormat": shaped}})
            except LLMError as exc:
                if exc.status != 400:
                    raise
                # A model that refuses the schema still answers in JSON, and code checks it.
                log.warning("ai_llm.schema_refused model=%s", self.model)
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
                status = response.status_code
                if status == 200:
                    return response
                if status not in RETRY_STATUS or attempt == ATTEMPTS:
                    message = f"The AI request failed ({status})."
                    raise LLMError(QUOTA_MESSAGE if status == 429 else message, status)
            time.sleep(self._retry_wait * attempt)
        raise LLMError("The AI request failed.")  # not reached; satisfies type checkers
