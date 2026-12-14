import asyncio
import json
import logging
from time import monotonic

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


class LoggedMCP(FastMCP):
    async def call_tool(self, name, arguments):
        if not config.MCP_LOG_CALLS:
            return await super().call_tool(name, arguments)
        start = monotonic()
        outcome = "exception"
        try:
            result = await super().call_tool(name, arguments)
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

mcp = LoggedMCP("arr-mcp", transport_security=_transport_security())
