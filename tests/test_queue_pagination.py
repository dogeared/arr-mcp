"""Shared Sonarr and Radarr queue behavior."""
import json

import httpx
import pytest

from tools import radarr, sonarr


@pytest.fixture(params=["sonarr", "radarr"])
def queue(request):
    name = request.param
    module = sonarr if name == "sonarr" else radarr
    return (
        f"http://{name}.test/api/v3/queue",
        getattr(module, f"{name}_queue"),
        getattr(module, f"{name}_queue_remove"),
    )


async def test_queue_reads_later_pages_before_filtering_or_removing(mock_http, queue):
    url, read, remove = queue

    def page(request):
        number = int(request.url.params.get("page", 1))
        assert number in (1, 2)
        status = "failed" if number == 2 else "downloading"
        return httpx.Response(200, json={
            "page": number, "pageSize": 1, "totalRecords": 2,
            "records": [{"id": number, "status": status}],
        })

    mock_http.get(url).mock(side_effect=page)
    delete = mock_http.delete(f"{url}/bulk").respond(status_code=200)
    out = await read(only_stuck=True)
    assert [item["id"] for item in out["items"]] == [2]
    assert (await remove([2]))["matched"] == 1
    assert not delete.called
    assert (await remove([2], confirm=True))["action"] == "removed"
    assert json.loads(delete.calls.last.request.content) == {"ids": [2]}


async def test_radarr_pending_replacement_on_later_page(mock_http):
    base = "http://radarr.test/api/v3"
    mock_http.get(f"{base}/movie/5").respond(json={"id": 5, "hasFile": True, "movieFileId": 9})
    mock_http.get(f"{base}/queue").mock(side_effect=[
        httpx.Response(200, json={"records": [{"movieId": 4}], "totalRecords": 2, "pageSize": 1}),
        httpx.Response(200, json={"records": [{"movieId": 5, "title": "Replacement"}]}),
    ])
    out = await radarr.radarr_delete_moviefile(5)
    assert out["pendingInQueue"][0]["title"] == "Replacement"


async def test_blocked_import_details_are_opt_in(mock_http, queue):
    url, read, _ = queue
    mock_http.get(url).respond(json={"records": [
        {"id": 1, "trackedDownloadState": "importPending"},
        {"id": 2, "trackedDownloadState": "importBlocked", "downloadClient": "client",
         "downloadId": "abc", "movieId": 5, "seriesId": 7, "episodeId": 12,
         "statusMessages": [{"title": "Import", "messages": ["Path missing"], "private": "omit"}]},
        {"id": 3, "status": "downloadClientUnavailable", "statusMessages": None},
    ]})
    assert "statusMessages" not in (await read())["items"][1]
    out = await read(only_stuck=True, detailed=True)
    assert [item["id"] for item in out["items"]] == [2, 3]
    blocked = out["items"][0]
    assert blocked["statusMessages"] == [{"title": "Import", "messages": ["Path missing"]}]
    assert blocked["downloadId"] == "abc" and blocked["seriesId"] == 7
    assert out["items"][1]["statusMessages"] == []


@pytest.mark.parametrize("state", ["failedPending", "failed"])
async def test_queue_limits_diagnostics(mock_http, state):
    mock_http.get("http://radarr.test/api/v3/queue").respond(json=[{
        "trackedDownloadState": state, "movie": {"id": 8},
        "statusMessages": [{"messages": ["message"] * 12}] * 12,
    }])
    item = (await radarr.radarr_queue(True, True))["items"][0]
    assert item["movieId"] == 8 and len(item["statusMessages"]) == 10
    assert all(len(group["messages"]) == 10 for group in item["statusMessages"])


@pytest.mark.parametrize("last", [
    {"records": []}, {"records": [{"id": 1}]},
    {"records": [{"id": 2}], "totalRecords": 3},
    {"records": [{"id": 2}], "page": 1},
])
async def test_partial_queue_blocks_removal(mock_http, queue, last):
    url, _, remove = queue
    mock_http.get(url).mock(side_effect=[
        httpx.Response(200, json={"records": [{"id": 1}], "totalRecords": 2, "pageSize": 1}),
        httpx.Response(200, json=last),
    ])
    with pytest.raises(ValueError, match="Incomplete"):
        await remove([1], confirm=True)
    assert all(call.request.method == "GET" for call in mock_http.calls)


async def test_missing_first_page(mock_http, queue):
    url, read, _ = queue
    mock_http.get(url).respond(json={"totalRecords": 1, "records": []})
    with pytest.raises(ValueError, match="Incomplete"):
        await read()


@pytest.mark.parametrize("payload", [
    None, {"records": ["x"]}, {"records": [{}], "totalRecords": None},
    {"records": [{}], "pageSize": "1"},
])
async def test_malformed_page(mock_http, queue, payload):
    url, read, _ = queue
    mock_http.get(url).respond(content=json.dumps(payload))
    with pytest.raises(ValueError, match="Incomplete"):
        await read()
