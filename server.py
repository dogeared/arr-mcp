"""arr-mcp — a Model Context Protocol server for the *arr media stack.

Exposes typed tools over Sonarr, Radarr, Prowlarr, Jellyseerr and Bazarr so an
MCP client (e.g. Claude) can drive the stack directly via each app's REST API —
no browser, no screen-scraping. The server holds the API keys itself; the client
never sees them.

Transport: streamable HTTP (the transport Claude's custom/remote connectors use).
Auth: a bearer token checked by an ASGI middleware (see config.MCP_AUTH_TOKEN).

Tools live in the `tools/` package, one module per element. Importing each
module registers its @mcp.tool() functions on the shared FastMCP instance
defined in mcp_instance.py.

Run locally:   python server.py
In Docker:     see Dockerfile / docker-compose.yml
"""
from __future__ import annotations

import hmac

import config
from version import __version__

from mcp_instance import mcp

# Importing these modules registers all tools on `mcp` as a side effect.
import tools.common  # noqa: F401,E402
import tools.sonarr  # noqa: F401,E402
import tools.radarr  # noqa: F401,E402
import tools.prowlarr  # noqa: F401,E402
import tools.bazarr  # noqa: F401,E402
import tools.jellyseerr  # noqa: F401,E402
import tools.jellyfin  # noqa: F401,E402


# --- ASGI app with bearer auth ----------------------------------------------
class _BearerAuth:
    """Minimal pure-ASGI middleware: require `Authorization: Bearer <token>` on
    every HTTP request (pure ASGI so it doesn't interfere with streamable-HTTP /
    SSE responses).

    Fails CLOSED: with no token configured every request gets a 401, unless
    `allow_unauthenticated` is set explicitly (MCP_ALLOW_UNAUTHENTICATED=true).
    The token comparison is constant-time.
    """

    def __init__(self, app, token: str, allow_unauthenticated: bool = False) -> None:
        self.app = app
        self.expected = f"Bearer {token}".encode() if token else None
        self.allow_unauthenticated = allow_unauthenticated

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        if self.expected is None:
            if self.allow_unauthenticated:
                await self.app(scope, receive, send)
                return
            await self._reject(send)
            return
        headers = dict(scope.get("headers") or [])
        auth = headers.get(b"authorization", b"")
        if not hmac.compare_digest(auth, self.expected):
            await self._reject(send)
            return
        await self.app(scope, receive, send)

    @staticmethod
    async def _reject(send) -> None:
        await send(
            {
                "type": "http.response.start",
                "status": 401,
                "headers": [
                    (b"content-type", b"text/plain"),
                    (b"www-authenticate", b"Bearer"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": b"Unauthorized"})


app = _BearerAuth(
    mcp.streamable_http_app(), config.MCP_AUTH_TOKEN, config.MCP_ALLOW_UNAUTHENTICATED
)


if __name__ == "__main__":
    import argparse
    import sys

    import uvicorn

    parser = argparse.ArgumentParser(description="Start arr-mcp")
    parser.add_argument("--stdio", action="store_true", help="Use local MCP standard input/output only")
    if parser.parse_args().stdio:
        mcp.run(transport="stdio")
        sys.exit(0)

    if not config.MCP_AUTH_TOKEN:
        if not config.MCP_ALLOW_UNAUTHENTICATED:
            sys.exit(
                "ERROR: MCP_AUTH_TOKEN is empty. Set a long random token, e.g.\n"
                "  python3 -c \"import secrets; print(secrets.token_urlsafe(48))\"\n"
                "or, ONLY for local development on a trusted machine, set "
                "MCP_ALLOW_UNAUTHENTICATED=true."
            )
        print(
            "WARNING: MCP_ALLOW_UNAUTHENTICATED=true and MCP_AUTH_TOKEN is empty — "
            "the endpoint is UNAUTHENTICATED. Never expose it beyond localhost."
        )
    print(f"arr-mcp {__version__} listening on {config.HOST}:{config.PORT}")
    uvicorn.run(app, host=config.HOST, port=config.PORT)
