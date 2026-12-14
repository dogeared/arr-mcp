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


class SelectedMCP(FastMCP):
    def __init__(self, *args, **kwargs):
        self.known_tools = set()
        super().__init__(*args, **kwargs)

    def add_tool(self, fn, *args, **kwargs):
        name = kwargs.get("name") or (args[0] if args else None) or fn.__name__
        self.known_tools.add(name)
        service = name.partition("_")[0]
        if name in config.MCP_DISABLED_TOOLS:
            return
        enabled = config.MCP_ENABLED_SERVICES
        if service in config.ALL_SERVICES:
            if enabled and service not in enabled:
                return
            if config.MCP_CONFIGURED_ONLY and config.ALL_SERVICES[service] is None:
                return
        if name in {"bazarr_download_episode_subtitle", "bazarr_sync_episode_subtitle"}:
            if (enabled and "sonarr" not in enabled) or (config.MCP_CONFIGURED_ONLY and not config.SONARR):
                return
        super().add_tool(fn, *args, **kwargs)


mcp = SelectedMCP("arr-mcp", transport_security=_transport_security())
