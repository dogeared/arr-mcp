import pytest

import config


def test_client_missing_url_or_key_is_none(monkeypatch):
    monkeypatch.delenv("NOPE_URL", raising=False)
    monkeypatch.setenv("NOPE_API_KEY", "k")
    assert config._client("NOPE_URL", "NOPE_API_KEY") is None
    monkeypatch.setenv("NOPE_URL", "http://x")
    monkeypatch.setenv("NOPE_API_KEY", "  ")
    assert config._client("NOPE_URL", "NOPE_API_KEY") is None


def test_client_built_when_configured(monkeypatch):
    monkeypatch.setenv("SVC_URL", "http://svc:1/")
    monkeypatch.setenv("SVC_API_KEY", "k")
    c = config._client("SVC_URL", "SVC_API_KEY", "api/v1", name="Svc")
    assert c.base == "http://svc:1"
    assert c.api_prefix == "api/v1"
    assert c.name == "Svc"


def test_bool_parsing(monkeypatch):
    for v in ("1", "true", "YES", "on"):
        monkeypatch.setenv("FLAG", v)
        assert config._bool("FLAG") is True
    for v in ("0", "false", "no", "off", "nope"):
        monkeypatch.setenv("FLAG", v)
        assert config._bool("FLAG") is False
    monkeypatch.setenv("FLAG", "")
    assert config._bool("FLAG", True) is True


def test_all_services_configured_in_tests():
    assert set(config.ALL_SERVICES) == {
        "lidarr", "sonarr", "radarr", "prowlarr", "jellyseerr", "bazarr", "jellyfin"
    }
    assert all(c is not None for c in config.ALL_SERVICES.values())


def test_service_specific_wiring():
    assert config.BAZARR.key_header == "X-API-KEY"
    assert config.JELLYFIN.key_header == "X-Emby-Token"
    assert config.JELLYFIN.api_prefix == ""
    assert config.JELLYSEERR.status_path == "status"
    assert config.PROWLARR.api_prefix == "api/v1"


async def test_seerr_config_never_mixes_keys(monkeypatch, mock_http):
    assert config._request_client().key == "jellyseerr-key"
    monkeypatch.setenv("SEERR_URL", "http://seerr.test/base")
    with pytest.raises(ValueError):
        config._request_client()
    monkeypatch.setenv("SEERR_API_KEY", "new")
    route = mock_http.get("http://seerr.test/base/api/v1/status").respond(json={})
    assert await config._request_client().ping()
    assert route.calls.last.request.headers["X-Api-Key"] == "new"
    monkeypatch.setenv("SEERR_URL", "  ")
    with pytest.raises(ValueError):
        config._request_client()
