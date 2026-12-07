"""OpenAI Responses API client."""

from __future__ import annotations

import json
import logging
from typing import Any

import httpx

from app.config import settings
from app.exceptions import APIError

logger = logging.getLogger(__name__)


class OpenAIResponsesClient:
    """Calls the Responses API and returns the raw response body."""

    def __init__(self, timeout: int | None = None) -> None:
        self.timeout = timeout or settings.openai_timeout_seconds
        self._client = httpx.AsyncClient(timeout=self.timeout, base_url="https://api.openai.com")
        self._api_key = settings.openai_api_key

    async def create_response(
        self,
        *,
        instructions: str,
        input_items: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        previous_response_id: str | None = None,
    ) -> dict[str, Any]:
        """Create one Responses API turn."""
        payload: dict[str, Any] = {
            "model": settings.openai_model,
            "input": input_items,
        }
        if previous_response_id:
            payload["previous_response_id"] = previous_response_id
        else:
            payload["instructions"] = instructions
        if tools:
            payload["tools"] = tools

        try:
            response = await self._client.post(
                "/v1/responses",
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            logger.exception("OpenAI request failed")
            raise APIError(
                "The assistant is unavailable right now.",
                code="AI_PROVIDER_ERROR",
                status_code=502,
                retryable=True,
            ) from exc
        return response.json()

    async def close(self) -> None:
        """Close the HTTP client."""
        await self._client.aclose()


def response_text(payload: dict[str, Any]) -> str:
    """Read assistant text from a Responses API payload."""
    if payload.get("output_text"):
        return str(payload["output_text"])
    parts: list[str] = []
    for item in payload.get("output") or []:
        if item.get("type") != "message":
            continue
        for content in item.get("content") or []:
            text = content.get("text")
            if text:
                parts.append(str(text))
    return "\n".join(parts).strip()


def function_calls(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Return function_call items from a Responses API payload."""
    calls = []
    for item in payload.get("output") or []:
        if item.get("type") == "function_call":
            calls.append(item)
    return calls


def parse_call_arguments(call: dict[str, Any]) -> tuple[str, Any, str]:
    """Return name, arguments, and call_id for a function call."""
    name = str(call.get("name") or "")
    call_id = str(call.get("call_id") or call.get("id") or "")
    raw = call.get("arguments") or {}
    if isinstance(raw, str):
        try:
            raw = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            raw = None
    return name, raw, call_id
