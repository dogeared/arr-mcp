import pytest
from mcp.server.fastmcp.exceptions import ToolError

import config
from server import mcp
from tools.redaction import _clean, _secrets


def test_non_mutating_filter(monkeypatch):
    monkeypatch.setattr(config.SONARR, "key", "abcde+b/c")
    source = {"rows": [{"Api_Key": "private", "name": "abcde%2Bb%2Fc", "enabled": True}]}
    assert _clean(source, _secrets()) == {"rows": [
        {"Api_Key": "<redacted>", "name": "<redacted>", "enabled": True},
    ]}
    assert source["rows"][0]["Api_Key"] == "private"


async def test_mcp_redacts_both_result_formats_and_exceptions(mock_http, monkeypatch):
    mock_http.get("http://sonarr.test/api/v3/health").respond(json=[
        {"message": "sonarr-key test-token", "password": "private", "status": "ok"},
    ])
    result = await mcp.call_tool("sonarr_health", {})
    assert "ok" in str(result)
    assert not any(key in str(result) for key in ("sonarr-key", "test-token", "private"))

    async def fail(*args, **kwargs):
        raise ValueError("bad radarr-key")

    monkeypatch.setattr(config.SONARR, "get", fail)
    with pytest.raises(ToolError) as error:
        await mcp.call_tool("sonarr_health", {})
    assert "radarr-key" not in str(error.value)


def test_short_secrets_and_named_fields():
    assert _clean(("in", "Downloading"), ["in"]) == ["<redacted>", "Downloading"]
    result = _clean({"name": "apiKey", "value": "private", "ClientSecret": "private"}, [])
    assert "private" not in str(result)


async def test_sync_tool():
    from mcp_instance import RedactedMCP
    app = RedactedMCP("test")

    @app.tool()
    def sync() -> dict:
        return {"Token": "private"}

    assert "private" not in str(await app.call_tool("sync", {}))


def test_environment_credentials_are_masked(monkeypatch):
    from tools.redaction import _clean, _secrets
    monkeypatch.setenv("RADARR_4K_API_KEY", "named-instance-key-123")
    monkeypatch.setenv("QBITTORRENT_PASSWORD", "torrent-password-456")
    text = "key=named-instance-key-123 pw=torrent-password-456"
    assert _clean(text, _secrets()) == "key=<redacted> pw=<redacted>"
