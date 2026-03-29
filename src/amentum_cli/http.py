from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from urllib import error, parse, request

from amentum_cli.cache import CacheStore
from amentum_cli.openapi import OperationSpec


class ApiError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        url: str | None = None,
        detail: Any = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.url = url
        self.detail = detail


def _decode_body(payload: bytes, content_type: str) -> Any:
    text = payload.decode("utf-8")
    if "json" in content_type.lower():
        return json.loads(text)
    return text


def execute_operation(
    operation: OperationSpec,
    params: dict[str, Any],
    api_key: str,
    cache_store: CacheStore,
    refresh: bool = False,
    timeout: float = 60.0,
) -> dict[str, Any]:
    url = operation.url
    cache_key = cache_store.key_for(operation.method, url, params)
    if not refresh:
        cached = cache_store.get(cache_key)
        if cached is not None:
            return {"from_cache": True, "payload": cached["payload"]}

    query = parse.urlencode(params, doseq=True)
    request_url = f"{url}?{query}" if query else url
    http_request = request.Request(
        request_url,
        method=operation.method,
        headers={
            "Accept": "application/json",
            "API-Key": api_key,
            "User-Agent": "amentum-cli/0.1.0",
        },
    )
    try:
        with request.urlopen(http_request, timeout=timeout) as response:
            body = response.read()
            content_type = response.headers.get("Content-Type", "application/json")
            payload = _decode_body(body, content_type)
    except error.HTTPError as exc:
        body = exc.read()
        content_type = exc.headers.get("Content-Type", "application/json")
        try:
            detail = _decode_body(body, content_type)
        except Exception:
            detail = body.decode("utf-8", errors="replace")
        raise ApiError(
            f"HTTP {exc.code}",
            status_code=exc.code,
            url=request_url,
            detail=detail,
        ) from exc
    except error.URLError as exc:
        raise ApiError(
            f"Failed to reach {request_url}",
            url=request_url,
            detail=str(exc.reason),
        ) from exc

    cache_store.set(
        cache_key,
        {
            "cached_at": datetime.now(UTC).isoformat(),
            "payload": payload,
        },
    )
    return {"from_cache": False, "payload": payload}
