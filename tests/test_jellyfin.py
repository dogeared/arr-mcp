"""Jellyfin tools: encoding config, PGS scan, artwork finder/refresh, season posters."""
import httpx
import pytest

from tools import jellyfin

BASE = "http://jellyfin.test"


def items(*its):
    return {"Items": list(its)}


async def test_encoding_config_trims_fields(mock_http):
    mock_http.get(f"{BASE}/System/Configuration/encoding").respond(json={
        "HardwareAccelerationType": "qsv", "EnableTonemapping": True, "Unrelated": 1,
    })
    out = await jellyfin.jellyfin_encoding_config()
    assert out["HardwareAccelerationType"] == "qsv"
    assert "Unrelated" not in out
    assert out["raw_keys"] == ["EnableTonemapping", "HardwareAccelerationType", "Unrelated"]


async def test_sessions_include_transcode_block(mock_http):
    mock_http.get(f"{BASE}/Sessions").respond(json=[{
        "UserName": "u", "PlayMethod": "Transcode", "NowPlayingItem": {"Name": "Film", "Type": "Movie"},
        "TranscodingInfo": {"IsVideoDirect": False, "VideoCodec": "h264",
                            "TranscodeReasons": ["SubtitleCodecNotSupported"]},
    }])
    out = await jellyfin.jellyfin_sessions()
    assert out["playing"] == 1
    t = out["sessions"][0]["transcode"]
    assert t["videoCodec"] == "h264" and t["transcodeReasons"] == ["SubtitleCodecNotSupported"]


def _media(*streams, path="/m/x.mkv"):
    return [{"Path": path, "MediaStreams": list(streams)}]


PGS = {"Type": "Subtitle", "Codec": "hdmv_pgs_subtitle", "Language": "eng"}
SRT = {"Type": "Subtitle", "Codec": "subrip", "Language": "eng", "IsExternal": True}
AUDIO = {"Type": "Audio", "Codec": "aac"}


@pytest.fixture
def pgs_library(mock_http):
    route = mock_http.get(f"{BASE}/Items").respond(json=items(
        {"Name": "PGS only", "Type": "Movie", "Id": "a", "MediaSources": _media(PGS, AUDIO)},
        {"Name": "PGS + SRT", "Type": "Movie", "Id": "b", "MediaSources": _media(PGS, SRT)},
        {"Name": "Plain", "Type": "Episode", "Id": "c", "MediaSources": _media(AUDIO)},
        {"Name": "No sources", "Type": "Movie", "Id": "d"},
    ))
    return route


async def test_pgs_scan_counts_and_flags(pgs_library):
    out = await jellyfin.jellyfin_pgs_scan(item_type="movies")
    assert out["scanned"] == 4 and out["pgs_count"] == 2 and out["pgs_missing_text"] == 1
    first = out["items"][0]
    assert first == {"name": "PGS only", "type": "Movie", "id": "a", "path": "/m/x.mkv",
                     "has_text_sub": False, "pgs_languages": ["eng"], "text_sub_langs": []}
    assert pgs_library.calls.last.request.url.params["IncludeItemTypes"] == "Movie"


async def test_pgs_scan_only_missing_text_and_limit(pgs_library):
    out = await jellyfin.jellyfin_pgs_scan(only_missing_text=True, limit=5)
    assert [i["id"] for i in out["items"]] == ["a"]
    out = await jellyfin.jellyfin_pgs_scan(limit=1)
    assert out["pgs_count"] == 2 and len(out["items"]) == 1


async def test_pgs_scan_paginates(mock_http):
    page = [{"Name": f"m{i}", "Id": str(i), "MediaSources": _media(PGS)} for i in range(500)]

    def handler(request):
        start = int(request.url.params["StartIndex"])
        return httpx.Response(200, json=items(*page) if start == 0 else items(
            {"Name": "last", "Id": "z", "MediaSources": _media(PGS)}))

    route = mock_http.get(f"{BASE}/Items").mock(side_effect=handler)
    out = await jellyfin.jellyfin_pgs_scan(limit=0)
    assert out["scanned"] == 501 and out["pgs_count"] == 501 and out["items"] == []
    assert route.call_count == 2


async def test_pgs_scan_empty_library(mock_http):
    mock_http.get(f"{BASE}/Items").respond(json=items())
    assert (await jellyfin.jellyfin_pgs_scan())["scanned"] == 0


@pytest.fixture
def art_library(mock_http):
    mock_http.get(f"{BASE}/Items").respond(json=items(
        {"Name": "Full", "Type": "Movie", "Id": "1", "ImageTags": {"Primary": "x"}, "BackdropImageTags": ["y"]},
        {"Name": "NoPoster", "Type": "Series", "Id": "2", "ProductionYear": 2001, "BackdropImageTags": ["y"]},
        {"Name": "NoBackdrop", "Type": "Movie", "Id": "3", "ImageTags": {"Primary": "x"}},
        {"Name": "Bare", "Type": "Movie", "Id": "4"},
    ))
    return mock_http


@pytest.mark.parametrize("image_type,expected", [
    ("primary", {"2": ["primary"], "4": ["primary"]}),
    ("backdrop", {"3": ["backdrop"], "4": ["backdrop"]}),
    ("any", {"2": ["primary"], "3": ["backdrop"], "4": ["primary", "backdrop"]}),
])
async def test_missing_images(art_library, image_type, expected):
    out = await jellyfin.jellyfin_missing_images(image_type=image_type)
    assert out["scanned"] == 4 and out["image_type"] == image_type
    assert {i["id"]: i["missing"] for i in out["items"]} == expected


@pytest.mark.parametrize("confirm", [False, True])
async def test_refresh_missing_rejects_negative_limit(art_library, confirm):
    with pytest.raises(ValueError, match="max_items"):
        await jellyfin.jellyfin_refresh_missing(max_items=-1, confirm=confirm)
    assert not art_library.calls


async def test_refresh_missing_preview_sends_nothing(art_library):
    out = await jellyfin.jellyfin_refresh_missing(max_items=1)
    assert out["action"] == "preview" and out["missing_count"] == 2 and out["would_refresh"] == 1
    assert all(c.request.method == "GET" for c in art_library.calls)


async def test_refresh_missing_confirm_queues_and_reports_errors(art_library, monkeypatch):
    async def no_sleep(_):
        return None

    monkeypatch.setattr(jellyfin.asyncio, "sleep", no_sleep)
    art_library.post(url__regex=rf"{BASE}/Items/2/Refresh.*").respond(status_code=204)
    art_library.post(url__regex=rf"{BASE}/Items/4/Refresh.*").respond(status_code=500)
    out = await jellyfin.jellyfin_refresh_missing(confirm=True)
    assert out["action"] == "queued" and out["queued"] == 1 and out["remaining"] == 0
    assert out["errors"][0]["id"] == "4"


async def test_unknown_action_does_not_refresh_item(mock_http):
    refresh = mock_http.post(url__regex=rf"{BASE}/Items/abc/Refresh.*").respond(status_code=204)
    out = await jellyfin.jellyfin_refresh_item(item_id="abc", action="list_poster", confirm=True)
    assert out["action"] == "error"
    assert not refresh.called


async def test_refresh_item_requires_target(mock_http):
    out = await jellyfin.jellyfin_refresh_item()
    assert out["action"] == "error" and mock_http.calls.call_count == 0


async def test_refresh_item_by_id_preview_then_confirm(mock_http):
    preview = await jellyfin.jellyfin_refresh_item(item_id="abc", replace_images=True)
    assert preview["action"] == "preview" and mock_http.calls.call_count == 0
    route = mock_http.post(url__regex=rf"{BASE}/Items/abc/Refresh.*").respond(status_code=204)
    out = await jellyfin.jellyfin_refresh_item(item_id="abc", replace_images=True, confirm=True)
    assert out["action"] == "queued"
    q = route.calls.last.request.url.params
    assert q["replaceAllImages"] == "true" and q["metadataRefreshMode"] == "Default"


async def test_refresh_item_confirm_error_is_reported(mock_http):
    mock_http.post(url__regex=rf"{BASE}/Items/abc/Refresh.*").respond(status_code=500)
    out = await jellyfin.jellyfin_refresh_item(item_id="abc", confirm=True)
    assert out["action"] == "error"


def series_and_seasons(request):
    p = request.url.params
    if p.get("IncludeItemTypes") == "Series":
        return httpx.Response(200, json=items(
            {"Name": "The Show (UK)", "Id": "s-uk", "ProductionYear": 2000},
            {"Name": "The Show", "Id": "s1", "ProductionYear": 2010},
        ))
    if p.get("IncludeItemTypes") == "Season":
        return httpx.Response(200, json=items(
            {"IndexNumber": 2, "Id": "se2", "Name": "Season 2"},
            {"IndexNumber": 1, "Id": "se1", "Name": "Season 1", "ImageTags": {"Primary": "p"}},
            {"IndexNumber": None, "Id": "sp", "Name": "Specials"},
        ))
    return httpx.Response(404)


@pytest.fixture
def show(mock_http):
    mock_http.get(f"{BASE}/Items").mock(side_effect=series_and_seasons)
    return mock_http


async def test_refresh_by_series_name_prefers_exact_match(show):
    out = await jellyfin.jellyfin_refresh_item(series_name="the show")
    assert out["params"]["matched_series"] == {"id": "s1", "name": "The Show", "year": 2010}


async def test_refresh_by_unknown_series_name(mock_http):
    mock_http.get(f"{BASE}/Items").respond(json=items())
    out = await jellyfin.jellyfin_refresh_item(series_name="nope")
    assert out["action"] == "error"


async def test_list_seasons_sorted_with_poster_flag(show):
    out = await jellyfin.jellyfin_refresh_item(series_name="The Show", action="list_seasons")
    assert [s["season"] for s in out["seasons"]] == [1, 2, None]
    assert out["seasons"][0]["hasPrimary"] is True and out["seasons"][1]["hasPrimary"] is False


async def test_list_seasons_unknown_series(mock_http):
    mock_http.get(f"{BASE}/Items").respond(json=items())
    out = await jellyfin.jellyfin_refresh_item(series_name="nope", action="list_seasons")
    assert out["action"] == "error"


async def test_list_posters_for_missing_season(show):
    out = await jellyfin.jellyfin_refresh_item(series_name="The Show", action="list_posters", season=9)
    assert out["action"] == "error" and "Season 9" in out["detail"]


async def test_list_posters(show):
    route = show.get(f"{BASE}/Items/se2/RemoteImages").respond(json={"Images": [
        {"ProviderName": "TheMovieDb", "Language": "en", "Width": 1000, "Height": 1500, "Url": "http://img/1"},
        {"ProviderName": "TheMovieDb", "Url": "http://img/2"},
    ]})
    out = await jellyfin.jellyfin_refresh_item(item_id="s1", action="list_posters", season=2,
                                               provider="TheMovieDb", limit=1)
    assert out["candidate_count"] == 2 and len(out["candidates"]) == 1
    assert out["candidates"][0]["url"] == "http://img/1"
    assert route.calls.last.request.url.params["providerName"] == "TheMovieDb"


async def test_set_poster_needs_url(show):
    out = await jellyfin.jellyfin_refresh_item(item_id="s1", action="set_poster", season=1)
    assert out["action"] == "error" and "image_url" in out["detail"]


async def test_set_poster_preview_then_confirm(show):
    preview = await jellyfin.jellyfin_refresh_item(item_id="s1", action="set_poster", season=1,
                                                   image_url="http://img/a b.jpg")
    assert preview["action"] == "preview"
    assert all(c.request.method == "GET" for c in show.calls)
    route = show.post(url__regex=rf"{BASE}/Items/se1/RemoteImages/Download.*").respond(status_code=204)
    out = await jellyfin.jellyfin_refresh_item(item_id="s1", action="set_poster", season=1,
                                               image_url="http://img/a b.jpg", confirm=True)
    assert out["action"] == "set"
    assert route.calls.last.request.url.params["imageUrl"] == "http://img/a b.jpg"


async def test_set_poster_error_is_reported(show):
    show.post(url__regex=rf"{BASE}/Items/se1/RemoteImages/Download.*").respond(status_code=500)
    out = await jellyfin.jellyfin_refresh_item(item_id="s1", action="set_poster", season=1,
                                               image_url="http://img/x", confirm=True)
    assert out["action"] == "error"


@pytest.mark.parametrize("kwargs", [{"item_type": "movie"}, {"image_type": "primry"}, {"image_type": ""}])
async def test_bad_artwork_filters_never_scan_or_refresh(mock_http, kwargs):
    with pytest.raises(ValueError):
        await jellyfin.jellyfin_refresh_missing(confirm=True, **kwargs)
    with pytest.raises(ValueError):
        await jellyfin.jellyfin_missing_images(**kwargs)
    assert not mock_http.calls


async def test_artwork_filter_choices_advertised():
    from server import mcp
    tools = {t.name: t for t in await mcp.list_tools()}
    for name in ("jellyfin_missing_images", "jellyfin_refresh_missing"):
        props = tools[name].inputSchema["properties"]
        assert set(props["item_type"]["enum"]) == set(jellyfin._IMG_TYPE_MAP)
        assert set(props["image_type"]["enum"]) == {"primary", "backdrop", "any"}


async def test_mcp_artwork_filter_keeps_case_insensitive_images(art_library):
    from server import mcp
    result = await mcp.call_tool("jellyfin_missing_images", {"image_type": "Primary"})
    assert "primary" in str(result)
