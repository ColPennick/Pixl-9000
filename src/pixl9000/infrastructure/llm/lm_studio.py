"""HTTP-Client für den lokalen LM-Studio-Server (OpenAI-kompatible Chat-Schnittstelle)."""

from __future__ import annotations

from typing import Any

import aiohttp

from pixl9000.core.errors import ExternalServiceError

ERROR_BODY_LIMIT = 1500


class LlmHttpError(ExternalServiceError):
    def __init__(self, status: int, body: str) -> None:
        super().__init__(f"LM Studio antwortete mit HTTP {status}: {body}")
        self.status = status
        self.body = body


async def request_completion(
    url: str,
    payload: dict[str, Any],
    timeout_seconds: float,
) -> dict[str, Any]:
    timeout = aiohttp.ClientTimeout(total=timeout_seconds)

    async with (
        aiohttp.ClientSession(timeout=timeout) as session,
        session.post(url, json=payload) as response,
    ):
        if response.status != 200:
            body = await response.text()
            raise LlmHttpError(response.status, body[:ERROR_BODY_LIMIT])

        return await response.json()


async def fetch_models(url: str, timeout_seconds: float) -> dict[str, Any]:
    """Modellliste der aktuellen REST-API (GET /api/v1/models)."""
    timeout = aiohttp.ClientTimeout(total=timeout_seconds)

    async with (
        aiohttp.ClientSession(timeout=timeout) as session,
        session.get(url) as response,
    ):
        if response.status != 200:
            body = await response.text()
            raise LlmHttpError(response.status, body[:ERROR_BODY_LIMIT])

        return await response.json()
