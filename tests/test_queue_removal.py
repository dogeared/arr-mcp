"""Shared Sonarr and Radarr queue behavior."""
import pytest

from tools import radarr, sonarr


@pytest.fixture(params=["sonarr", "radarr"])
def queue(request):
    name = request.param
    module = sonarr if name == "sonarr" else radarr
    return (
        f"http://{name}.test/api/v3/queue",
        getattr(module, f"{name}_queue_remove"),
    )


async def test_queue_removal_rechecks_missing_ids_before_delete(mock_http, queue):
    url, remove = queue
    mock_http.get(url).respond(json=[{"id": 1}])
    delete = mock_http.delete(f"{url}/bulk").respond(status_code=200)
    preview = await remove([1, 2])
    assert preview["action"] == "preview" and preview["missingIds"] == [2]
    out = await remove([1, 2], confirm=True)
    assert out["action"] == "error" and out["missingIds"] == [2]
    assert not delete.called


async def test_queue_removal_rejects_empty_request(mock_http, queue):
    _, remove = queue
    with pytest.raises(ValueError, match="queue_ids"):
        await remove([], confirm=True)
    assert not mock_http.calls
