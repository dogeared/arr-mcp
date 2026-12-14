from urllib.parse import parse_qs

import pytest

from tools.sabnzbd import sabnzbd_jobs


@pytest.fixture(autouse=True)
def credentials(monkeypatch):
    monkeypatch.setenv("SABNZBD_URL", "http://sab.test/base/")
    monkeypatch.setenv("SABNZBD_API_KEY", "private")


@pytest.mark.parametrize("view", ["queue", "history"])
async def test_jobs(mock_http, view):
    route = mock_http.post("http://sab.test/base/api").respond(json={
        view: {"slots": [{"nzo_id": "job", "url": "secret", "status": "Failed"}, {}]},
    })
    out = await sabnzbd_jobs(view, 1, 5)
    req = route.calls.last.request
    assert "private" not in str(req.url)
    assert parse_qs(req.content.decode()) == {
        "mode": [view], "apikey": ["private"], "limit": ["1"], "start": ["5"], "output": ["json"]}
    assert out["items"] == [{"nzo_id": "job", "status": "Failed"}]


async def test_bad_view_and_auth_error(mock_http):
    with pytest.raises(ValueError):
        await sabnzbd_jobs("invalid")
    mock_http.post("http://sab.test/base/api").respond(json={"error": "secret"})
    with pytest.raises(ValueError, match="permissions") as error:
        await sabnzbd_jobs()
    assert "secret" not in str(error.value) and len(mock_http.calls) == 1


async def test_http_failure_hides_key(mock_http):
    import httpx
    mock_http.post("http://sab.test/base/api").respond(status_code=403)
    with pytest.raises(httpx.HTTPStatusError) as exc:
        await sabnzbd_jobs()
    assert "private" not in str(exc.value)
