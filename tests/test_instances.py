import asyncio
import pytest

import config
from arr_client import Arr
from server import mcp
from tools import radarr, sonarr


async def test_schemas_expose_instance():
    for tool in await mcp.list_tools():
        if tool.name.startswith(("sonarr_", "radarr_")):
            assert "instance" in tool.inputSchema["properties"], tool.name


async def test_concurrent_servers_are_isolated(mock_http, monkeypatch):
    monkeypatch.setattr(config, "RADARR_INSTANCES", {"4k": Arr("http://uhd.test", "uhd")})
    default = mock_http.get("http://radarr.test/api/v3/movie").respond(json=[{"id": 1, "title": "HD"}])
    uhd = mock_http.get("http://uhd.test/api/v3/movie").respond(json=[{"id": 1, "title": "UHD"}])
    a, b = await asyncio.gather(radarr.radarr_movies(), radarr.radarr_movies(instance="4k"))
    assert a[0]["title"] == "HD" and b[0]["title"] == "UHD"
    assert default.calls.last.request.headers["x-api-key"] == "radarr-key"
    assert uhd.calls.last.request.headers["x-api-key"] == "uhd"


async def test_write_never_guesses_instance(mock_http, monkeypatch):
    monkeypatch.setattr(config, "SONARR_INSTANCES", {"anime": Arr("http://anime.test", "key")})
    for name in (None, "unknown", ""):
        with pytest.raises(ValueError):
            await sonarr.sonarr_search_episodes([1], instance=name)
    assert not mock_http.calls
    for name, host in (("anime", "anime"), ("default", "sonarr")):
        route = mock_http.post(f"http://{host}.test/api/v3/command").respond(json={"id": 1})
        await sonarr.sonarr_search_episodes([1], instance=name)
        assert route.call_count == 1


@pytest.mark.parametrize("value", ["default", "Bad", "hd", "hd,hd"])
def test_instance_config(monkeypatch, value):
    monkeypatch.setenv("RADARR_INSTANCES", value)
    with pytest.raises(ValueError):
        config._instances("RADARR")


async def test_custom_formats_read_and_instance_confirmation(mock_http, monkeypatch):
    monkeypatch.setattr(config, "RADARR_INSTANCES", {"4k": Arr("http://uhd.test", "key")})
    mock_http.get("http://radarr.test/api/v3/customformat").respond(json=[])
    assert await radarr.radarr_custom_formats() == []
    mock_http.get("http://uhd.test/api/v3/movie/1").respond(json={"id": 1, "title": "Example"})
    preview = await radarr.radarr_delete_movie(1, instance="4k")
    assert preview["preview_instance"] == "4k"
    with pytest.raises(ValueError):
        await radarr.radarr_delete_movie(1, confirm=True, instance="default", preview_instance="4k")
    assert all(c.request.method == "GET" for c in mock_http.calls)
    route = mock_http.delete("http://uhd.test/api/v3/movie/1").respond(status_code=200)
    await radarr.radarr_delete_movie(1, confirm=True, instance="4k", preview_instance="4k")
    assert route.called
