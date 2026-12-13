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
