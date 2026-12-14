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


# Register through @mcp.tool or add_tool so this policy always applies.
# New tools are unavailable in read-only mode until explicitly reviewed.
_READ_TOOLS = {
    "bazarr_episode_subtitle_search",
    "bazarr_movie_subtitle_search",
    "bazarr_status",
    "bazarr_wanted_movies",
    "bazarr_wanted_series",
    "jellyfin_encoding_config",
    "jellyfin_missing_images",
    "jellyfin_pgs_scan",
    "jellyfin_sessions",
    "jellyseerr_issues",
    "jellyseerr_media_search",
    "jellyseerr_request_detail",
    "jellyseerr_requests",
    "prowlarr_health",
    "prowlarr_indexer_detail",
    "prowlarr_indexers",
    "prowlarr_search",
    "radarr_health",
    "radarr_history",
    "radarr_interactive_search",
    "radarr_movie_detail",
    "radarr_movies",
    "radarr_quality_profiles",
    "radarr_queue",
    "radarr_root_folders",
    "radarr_tags",
    "sonarr_episode_files",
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
    "stack_health",
}


class ArrMCP(FastMCP):
    def add_tool(self, fn, *args, **kwargs):
        name = kwargs.get("name") or (args[0] if args else None) or fn.__name__
        if config.MCP_READ_ONLY and name not in _READ_TOOLS:
            return
        super().add_tool(fn, *args, **kwargs)


mcp = ArrMCP("arr-mcp", transport_security=_transport_security())
