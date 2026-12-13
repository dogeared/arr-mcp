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


mcp = FastMCP("arr-mcp", transport_security=_transport_security())
