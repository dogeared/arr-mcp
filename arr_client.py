"""Thin async HTTP client for *arr-family REST APIs.

One class covers Sonarr, Radarr, Prowlarr, Jellyseerr and Bazarr — they only
differ by API version prefix and the name of the API-key header. Instances are
created from environment variables in config.py and are `None` when a service
isn't configured, so tools can degrade gracefully.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any, Optional

import httpx

# Per-request timeout. Searches/commands return immediately (they queue), so a
# short-ish timeout is fine; large list endpoints (episodes) are still quick.
DEFAULT_TIMEOUT = 30.0


async def _strip_cookie(request: httpx.Request) -> None:
    # The pool is shared by callers. Only the configured service key authenticates.
    request.headers.pop("cookie", None)


class Arr:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        api_prefix: str = "api/v3",
        key_header: str = "X-Api-Key",
        name: str = "service",
        status_path: str = "system/status",
    ) -> None:
        self.base = base_url.rstrip("/")
        self.key = api_key
        self.api_prefix = api_prefix.strip("/")
        self.key_header = key_header
        self.name = name
        # Endpoint used by stack_health and ping(). The *arrs and Bazarr use system/status;
        # Jellyseerr uses status and Jellyfin uses System/Info.
        self.status_path = status_path
        self._pool: httpx.AsyncClient | None = None

    @asynccontextmanager
    async def lifespan(self):
        """Own one pool per service for the lifetime of the running server."""
        if self._pool is not None:
            raise RuntimeError("Service client is already running")
        async with httpx.AsyncClient(
            timeout=DEFAULT_TIMEOUT,
            limits=httpx.Limits(keepalive_expiry=2.0),
            event_hooks={"request": [_strip_cookie]},
        ) as pool:
            self._pool = pool
            try:
                yield
            finally:
                self._pool = None

    @asynccontextmanager
    async def _client(self):
        if self._pool is not None:
            yield self._pool
        else:
            # Direct callers outside the server lifespan still own their client.
            async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
                yield client

    def _headers(self) -> dict[str, str]:
        return {self.key_header: self.key, "Content-Type": "application/json"}

    def _url(self, path: str) -> str:
        # api_prefix is "" for Jellyfin (endpoints at server root); guard against
        # emitting a double slash (base//path), which Jellyfin 404s on.
        prefix = f"/{self.api_prefix}" if self.api_prefix else ""
        return f"{self.base}{prefix}/{path.lstrip('/')}"

    async def get(self, path: str, params: Optional[dict] = None, *, accept: str | None = None) -> Any:
        headers = self._headers()
        if accept:
            headers["Accept"] = accept
        async with self._client() as c:
            r = await c.get(self._url(path), headers=headers, params=params)
            r.raise_for_status()
            return r.json()

    async def post(
        self, path: str, json: Optional[dict] = None, timeout: Optional[float] = None
    ) -> Any:
        async with self._client() as c:
            r = await c.post(self._url(path), headers=self._headers(), json=json or {},
                             timeout=timeout or DEFAULT_TIMEOUT)
            r.raise_for_status()
            return r.json() if r.content else {}

    async def put(self, path: str, json: Optional[dict] = None) -> Any:
        async with self._client() as c:
            r = await c.put(self._url(path), headers=self._headers(), json=json or {})
            r.raise_for_status()
            return r.json() if r.content else {}

    async def post_raw(self, path: str, timeout: Optional[float] = None) -> Any:
        """POST with no JSON body/content-type (some *arr action endpoints, e.g.
        Prowlarr indexer/testall, 400 on an empty `{}` body)."""
        async with self._client() as c:
            r = await c.post(self._url(path), headers={self.key_header: self.key},
                             timeout=timeout or DEFAULT_TIMEOUT)
            r.raise_for_status()
            return r.json() if r.content else {}

    async def post_form(self, path: str, data: dict, timeout: Optional[float] = None) -> Any:
        """POST a FORM-encoded body (application/x-www-form-urlencoded) with the
        API-key header and NO JSON content-type. Bazarr's write endpoints (e.g.
        subtitle downloads) expect form data, not JSON."""
        async with self._client() as c:
            r = await c.post(
                self._url(path), headers={self.key_header: self.key}, data=data,
                timeout=timeout or DEFAULT_TIMEOUT,
            )
            r.raise_for_status()
            return r.json() if r.content else {}

    async def patch_form(self, path: str, data: dict, timeout: Optional[float] = None) -> Any:
        """PATCH a FORM-encoded body (application/x-www-form-urlencoded) with the
        API-key header and NO JSON content-type. Bazarr's subtitle-action endpoint
        (PATCH /subtitles — sync, translate, …) expects form data, not JSON.
        ffsubsync runs can be slow, so this allows a longer timeout."""
        async with self._client() as c:
            r = await c.request(
                "PATCH", self._url(path), headers={self.key_header: self.key}, data=data,
                timeout=timeout or DEFAULT_TIMEOUT
            )
            r.raise_for_status()
            return r.json() if r.content else {}

    async def delete(
        self, path: str, json: Optional[dict] = None, params: Optional[dict] = None
    ) -> int:
        async with self._client() as c:
            r = await c.request(
                "DELETE",
                self._url(path),
                headers=self._headers(),
                json=json,
                params=params,
            )
            r.raise_for_status()
            return r.status_code

    async def ping(self) -> bool:
        """Cheap reachability check via the service's system status endpoint."""
        try:
            await self.get(self.status_path)
            return True
        except Exception:
            return False
