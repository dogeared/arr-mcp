import asyncio
import json
import logging
from time import monotonic

import httpx
from mcp.server.fastmcp.exceptions import ToolError
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

import config


def _transport_security() -> TransportSecuritySettings:
    # The listener's bind address is independent of the Host clients send.
    loopback = ["127.0.0.1:*", "localhost:*", "[::1]:*"]
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=loopback + config.MCP_ALLOWED_HOSTS,
        allowed_origins=[f"http://{host}" for host in loopback] + config.MCP_ALLOWED_ORIGINS,
    )


_calls = logging.getLogger("arr_mcp.calls")
if config.MCP_LOG_CALLS:
    _calls.addHandler(logging.StreamHandler())
    _calls.propagate = False
    _calls.setLevel(logging.INFO)


def _service_error(exc: httpx.HTTPError) -> dict:
    """A timeout after a write can mean it succeeded. Never suggest replaying it."""
    status = None
    transient = False
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        transient = status in (408, 429, 502, 503, 504)
        kind = {401: "authentication", 403: "permission", 404: "not_found",
                409: "conflict", 429: "rate_limited"}.get(status, "http_error")
    elif isinstance(exc, httpx.TimeoutException):
        kind, transient = "timeout", True
    else:
        transient = isinstance(exc, (httpx.NetworkError, httpx.RemoteProtocolError))
        kind = "connection" if transient else "http_error"
    try:
        read = exc.request.method == "GET"
    except RuntimeError:
        read = False
    return {"category": kind, "status": status, "retryable": read and transient}


# Register through @mcp.tool or add_tool so this policy always applies.
# New tools are unavailable in read-only mode until explicitly reviewed.
_READ_TOOLS = {
    "bazarr_episode_subtitle_search",
    "bazarr_movie_subtitle_search",
    "bazarr_status",
    "bazarr_wanted_movies",
    "bazarr_wanted_series",
    "cleanuparr_events",
    "stack_recent_activity",
    "emby_sessions",
    "jellyfin_encoding_config",
    "jellyfin_missing_images",
    "jellyfin_pgs_scan",
    "jellyfin_sessions",
    "jellyseerr_issues",
    "jellyseerr_media_search",
    "jellyseerr_request_detail",
    "jellyseerr_requests",
    "lidarr_albums",
    "lidarr_artists",
    "nzbget_queue",
    "plex_sessions",
    "prowlarr_health",
    "prowlarr_indexer_detail",
    "prowlarr_indexers",
    "prowlarr_search",
    "qbittorrent_queue",
    "radarr_analyze_quality_profile",
    "radarr_explain_rejections",
    "radarr_health",
    "radarr_history",
    "radarr_interactive_search",
    "radarr_movie_detail",
    "radarr_movies",
    "radarr_quality_profiles",
    "radarr_queue",
    "radarr_root_folders",
    "radarr_tags",
    "stack_upgrade_candidates",
    "recyclarr_config",
    "sabnzbd_jobs",
    "sonarr_episode_files",
    "sonarr_explain_rejections",
    "sonarr_health",
    "sonarr_history",
    "sonarr_interactive_search",
    "sonarr_lookup",
    "sonarr_missing_episodes",
    "sonarr_quality_profiles",
    "sonarr_queue",
    "sonarr_release_profiles",
    "sonarr_root_folders",
    "sonarr_series",
    "sonarr_series_detail",
    "sonarr_tags",
    "stack_storage",
    "stack_diagnose_import",
    "stack_library_audit",
    "stack_diagnose_missing",
    "stack_diagnose_download",
    "stack_health",
    "stack_config_check",
    "stack_trace_request",
    "tautulli_activity",
}


class ArrMCP(FastMCP):
    """Applies every registration policy. Known names are recorded before any
    filter so MCP_DISABLED_TOOLS can be validated, and a tool is registered
    only if read-only mode and the catalog filters all allow it."""

    def __init__(self, *args, **kwargs):
        self.known_tools = set()
        super().__init__(*args, **kwargs)

    async def call_tool(self, name, arguments):
        if not config.MCP_LOG_CALLS:
            return await self._classified_call(name, arguments)
        start = monotonic()
        outcome = "exception"
        try:
            result = await self._classified_call(name, arguments)
            outcome = "returned"
            return result
        except asyncio.CancelledError:
            outcome = "cancelled"
            raise
        finally:
            _calls.info(json.dumps({
                "event": "mcp_call", "tool": name if self._tool_manager.get_tool(name) else "unknown",
                "outcome": outcome, "elapsed_ms": round((monotonic() - start) * 1000),
            }))

    async def _classified_call(self, name, arguments):
        # Unhandled HTTP failures become a JSON category/status/retry hint
        # without request URLs. Tools' own error dictionaries are untouched.
        try:
            return await super().call_tool(name, arguments)
        except ToolError as exc:
            if isinstance(exc.__cause__, httpx.HTTPError):
                raise ToolError(json.dumps(_service_error(exc.__cause__))) from None
            raise

    def add_tool(self, fn, *args, **kwargs):
        name = kwargs.get("name") or (args[0] if args else None) or fn.__name__
        self.known_tools.add(name)
        if config.MCP_READ_ONLY and name not in _READ_TOOLS:
            return
        if name in config.MCP_DISABLED_TOOLS:
            return
        service = name.partition("_")[0]
        if name == "stack_upgrade_candidates":
            service = "radarr"
        enabled = config.MCP_ENABLED_SERVICES
        if service in config.ALL_SERVICES:
            if enabled and service not in enabled:
                return
            if config.MCP_CONFIGURED_ONLY and config.ALL_SERVICES[service] is None:
                return
        elif service in config.EXTRA_SERVICES:
            if enabled and service not in enabled:
                return
            if config.MCP_CONFIGURED_ONLY and not config.EXTRA_SERVICES[service]:
                return
        if name in {"bazarr_download_episode_subtitle", "bazarr_sync_episode_subtitle"}:
            if (enabled and "sonarr" not in enabled) or (config.MCP_CONFIGURED_ONLY and not config.SONARR):
                return
        super().add_tool(_redacted(fn), *args, **kwargs)


def _redacted(fn):
    """Mask configured secrets in results and error messages at the MCP boundary."""
    from functools import wraps
    from inspect import isawaitable
    from tools.redaction import _clean, _secrets

    @wraps(fn)
    async def filtered(*args, **kwargs):
        try:
            result = fn(*args, **kwargs)
            if isawaitable(result):
                result = await result
        except httpx.HTTPError:
            raise  # call_tool replaces the message, URL included, with a classification
        except Exception as exc:
            message = _clean(str(exc), _secrets())
            if message != str(exc):
                raise ValueError(message) from None
            raise
        return _clean(result, _secrets())

    return filtered


# Earlier names for the same class, kept for imports in tests.
LoggedMCP = RedactedMCP = SelectedMCP = ArrMCP

mcp = ArrMCP("arr-mcp", transport_security=_transport_security())
