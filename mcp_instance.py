import json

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


class ServiceErrors(FastMCP):
    async def call_tool(self, name, arguments):
        try:
            return await super().call_tool(name, arguments)
        except ToolError as exc:
            if isinstance(exc.__cause__, httpx.HTTPError):
                raise ToolError(json.dumps(_service_error(exc.__cause__))) from None
            raise


mcp = ServiceErrors("arr-mcp", transport_security=_transport_security())
