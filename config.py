"""Configuration loaded from environment variables.

Each service is optional: if its URL and API key are both present, a client is
built; otherwise it's `None` and the corresponding tools return a clear
"not configured" message instead of crashing.
"""
from __future__ import annotations

import os
from typing import Optional

from arr_client import Arr


def _bool(name: str, default: bool = False) -> bool:
    v = os.getenv(name)
    if v is None or v.strip() == "":
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")


def _client(
    url_var: str,
    key_var: str,
    api_prefix: str = "api/v3",
    key_header: str = "X-Api-Key",
    name: str = "",
    status_path: str = "system/status",
) -> Optional[Arr]:
    url = os.getenv(url_var, "").strip()
    key = os.getenv(key_var, "").strip()
    if not url or not key:
        return None
    return Arr(url, key, api_prefix=api_prefix, key_header=key_header, name=name or url_var,
               status_path=status_path)


# --- Services ---------------------------------------------------------------
# Sonarr / Radarr / Prowlarr use the standard *arr scheme (X-Api-Key header).
# Jellyseerr uses X-Api-Key on /api/v1. Bazarr uses X-API-KEY on /api.
SONARR = _client("SONARR_URL", "SONARR_API_KEY", "api/v3", name="Sonarr")
RADARR = _client("RADARR_URL", "RADARR_API_KEY", "api/v3", name="Radarr")
PROWLARR = _client("PROWLARR_URL", "PROWLARR_API_KEY", "api/v1", name="Prowlarr")
JELLYSEERR = _client("JELLYSEERR_URL", "JELLYSEERR_API_KEY", "api/v1", name="Jellyseerr",
                     status_path="status")
BAZARR = _client("BAZARR_URL", "BAZARR_API_KEY", "api", key_header="X-API-KEY", name="Bazarr")
# Jellyfin has no /api/vX prefix (endpoints live at the server root) and uses the
# X-Emby-Token auth header instead of X-Api-Key.
JELLYFIN = _client("JELLYFIN_URL", "JELLYFIN_API_KEY", "", key_header="X-Emby-Token", name="Jellyfin",
                   status_path="System/Info")

# --- Endpoint auth ----------------------------------------------------------
def _csv(name: str) -> list[str]:
    return [value.strip() for value in os.getenv(name, "").split(",") if value.strip()]


MCP_ALLOWED_HOSTS = _csv("MCP_ALLOWED_HOSTS")
MCP_ALLOWED_ORIGINS = _csv("MCP_ALLOWED_ORIGINS")
MCP_AUTH_TOKEN = os.getenv("MCP_AUTH_TOKEN", "").strip()
# Escape hatch for local development ONLY: serve with no bearer token. Without
# this, an empty MCP_AUTH_TOKEN makes the server refuse to start (fail closed).
MCP_ALLOW_UNAUTHENTICATED = _bool("MCP_ALLOW_UNAUTHENTICATED", False)

HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8787"))

ALL_SERVICES = {
    "sonarr": SONARR,
    "radarr": RADARR,
    "prowlarr": PROWLARR,
    "jellyseerr": JELLYSEERR,
    "bazarr": BAZARR,
    "jellyfin": JELLYFIN,
}


def _instances(service: str) -> dict[str, Arr]:
    import re
    clients = {}
    for name in _csv(f"{service}_INSTANCES"):
        if not re.fullmatch("[a-z0-9_]{1,32}", name) or name == "default" or name in clients:
            raise ValueError(f"Invalid or duplicate name in {service}_INSTANCES")
        prefix = f"{service}_{name.upper()}"
        client = _client(f"{prefix}_URL", f"{prefix}_API_KEY", name=f"{service}:{name}")
        if client is None:
            raise ValueError(f"Set both {prefix}_URL and {prefix}_API_KEY")
        clients[name] = client
    return clients


SONARR_INSTANCES = _instances("SONARR")
RADARR_INSTANCES = _instances("RADARR")
