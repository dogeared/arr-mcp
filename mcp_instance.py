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


class RedactedMCP(FastMCP):
    def add_tool(self, fn, *args, **kwargs):
        from functools import wraps
        from inspect import isawaitable
        from tools.redaction import _clean, _secrets

        @wraps(fn)
        async def filtered(*args, **kwargs):
            try:
                result = fn(*args, **kwargs)
                if isawaitable(result):
                    result = await result
            except Exception as exc:
                message = _clean(str(exc), _secrets())
                if message != str(exc):
                    raise ValueError(message) from None
                raise
            return _clean(result, _secrets())

        super().add_tool(filtered, *args, **kwargs)


mcp = RedactedMCP("arr-mcp", transport_security=_transport_security())
