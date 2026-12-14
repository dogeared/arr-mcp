"""Shared fixtures.

Environment variables are set BEFORE any project module is imported, because
config.py builds its service clients at import time. Every service points at a
fake `*.test` host; respx intercepts all HTTP so nothing leaves the process.
"""
from __future__ import annotations

import os

SERVICES = {
    "LIDARR": "http://lidarr.test",
    "SONARR": "http://sonarr.test",
    "RADARR": "http://radarr.test",
    "PROWLARR": "http://prowlarr.test",
    "JELLYSEERR": "http://jellyseerr.test",
    "BAZARR": "http://bazarr.test",
    "JELLYFIN": "http://jellyfin.test",
}
for _name, _url in SERVICES.items():
    os.environ[f"{_name}_URL"] = _url
    os.environ[f"{_name}_API_KEY"] = f"{_name.lower()}-key"
os.environ.pop("SEERR_URL", None)
os.environ.pop("SEERR_API_KEY", None)
os.environ["MCP_AUTH_TOKEN"] = "test-token"
os.environ.pop("MCP_ALLOW_UNAUTHENTICATED", None)

import pytest  # noqa: E402
import respx  # noqa: E402

import server  # noqa: E402,F401  (registers every tool)


@pytest.fixture
def mock_http():
    """A respx router that fails the test on any request it doesn't expect."""
    with respx.mock(assert_all_called=False, assert_all_mocked=True) as router:
        yield router


def methods(router) -> list[str]:
    """HTTP methods of every request the router saw, in order."""
    return [call.request.method for call in router.calls]
