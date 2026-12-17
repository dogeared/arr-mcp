import httpx
import pytest

from tools.library_audit import stack_library_audit


def library(mock_http):
    mock_http.get("http://radarr.test/api/v3/movie").respond(json=[
        {"id": 1, "tmdbId": 4, "hasFile": True}, {"id": 2, "tmdbId": 5, "hasFile": False},
        {"id": 3, "tmdbId": 6, "hasFile": True, "path": "private"}, {"id": 4, "hasFile": True},
    ])


async def test_jellyfin_pages(mock_http):
    library(mock_http)
    route = mock_http.get("http://jellyfin.test/Items").mock(side_effect=[
        httpx.Response(200, json={"Items": [{"Id": "a"}], "TotalRecordCount": 2}),
        httpx.Response(200, json={"Items": [{"Id": "b", "ProviderIds": {"TMDB": "4"}}], "TotalRecordCount": 2}),
    ])
    result = await stack_library_audit("jellyfin")
    assert route.calls.last.request.url.params["StartIndex"] == "1"
    assert result["matched"] == result["unmatched"] == result["serverWithoutTmdb"] == result["radarrWithoutTmdb"] == 1
    assert result["items"][0]["id"] == 3 and "private" not in str(result)


async def test_plex_guid_and_token(mock_http, monkeypatch):
    library(mock_http)
    monkeypatch.setenv("PLEX_URL", "http://plex.test")
    monkeypatch.setenv("PLEX_TOKEN", "secret")
    mock_http.get("http://plex.test/library/sections").respond(json={
        "MediaContainer": {"Directory": [{"type": "movie", "key": "1"}, {"type": "show", "key": "2"}]},
    })
    route = mock_http.get("http://plex.test/library/sections/1/all").respond(json={"MediaContainer": {
        "totalSize": 1, "Metadata": [{"ratingKey": "1", "Guid": [{"id": "tmdb://6"}]}],
    }})
    result = await stack_library_audit("plex")
    assert result["items"][0]["id"] == 1
    assert route.calls.last.request.headers["X-Plex-Token"] == "secret"


async def test_incomplete_scan(mock_http):
    mock_http.get("http://jellyfin.test/Items").respond(json={"Items": [{"Id": "a"}], "TotalRecordCount": 2})
    with pytest.raises(ValueError, match="repeated"):
        await stack_library_audit("jellyfin")


async def test_legacy_agent_and_second_section(mock_http, monkeypatch):
    library(mock_http)
    monkeypatch.setenv("PLEX_URL", "http://plex.test")
    monkeypatch.setenv("PLEX_TOKEN", "secret")
    mock_http.get("http://plex.test/library/sections").respond(json={
        "MediaContainer": {"Directory": [{"type": "movie", "key": key} for key in ("1", "2")]},
    })
    for section, tmdb in [(1, 4), (2, 6)]:
        mock_http.get(f"http://plex.test/library/sections/{section}/all").respond(json={
            "MediaContainer": {"totalSize": 1, "Metadata": [
                {"ratingKey": str(section), "guid": f"com.plexapp.agents.themoviedb://{tmdb}?lang=en"},
            ]},
        })
    assert (await stack_library_audit("plex"))["matched"] == 2


async def test_audit_guards(mock_http, monkeypatch):
    import config
    with pytest.raises(ValueError):
        await stack_library_audit("plex", offset=-1)
    monkeypatch.setattr(config, "MCP_ENABLED_SERVICES", {"radarr", "jellyfin"})
    with pytest.raises(ValueError, match="disabled"):
        await stack_library_audit("plex")
    monkeypatch.setattr(config, "MCP_DISABLED_TOOLS", {"radarr_movies"})
    with pytest.raises(ValueError, match="disabled"):
        await stack_library_audit("jellyfin")
    assert not mock_http.calls
