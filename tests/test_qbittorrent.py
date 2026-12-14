import pytest

from tools.qbittorrent import qbittorrent_queue

BASE = "http://q.test/base/api/v2"


@pytest.fixture(autouse=True)
def credentials(monkeypatch):
    for name, value in {"URL": "http://q.test/base", "USERNAME": "user", "PASSWORD": "private"}.items():
        monkeypatch.setenv("QBITTORRENT_" + name, value)


@pytest.mark.parametrize("code,body", [(200, "Ok."), (204, "")])
async def test_queue_session_and_projection(mock_http, code, body):
    mock_http.post(BASE + "/auth/login").respond(status_code=code, text=body, headers={"Set-Cookie": "SID=foo; Path=/"})
    route = mock_http.get(BASE + "/torrents/info").respond(json=[{"name": "File", "tracker": "secret"}])
    logout = mock_http.post(BASE + "/auth/logout").respond(text="Ok.")
    out = await qbittorrent_queue("errored", 1, 3)
    req = route.calls.last.request
    assert req.headers["cookie"] == "SID=foo" and req.url.params["filter"] == "errored"
    assert req.url.params["offset"] == "3" and logout.called
    assert out["items"][0]["name"] == "File" and "secret" not in str(out)


async def test_login_failure_and_limit(mock_http):
    mock_http.post(BASE + "/auth/login").respond(text="Fails.")
    with pytest.raises(ValueError, match="login failed"):
        await qbittorrent_queue()
    with pytest.raises(ValueError):
        await qbittorrent_queue(limit=0)
    assert len(mock_http.calls) == 1


@pytest.mark.parametrize("login", [403, 204])
async def test_auth_and_queue_failure(mock_http, login):
    import httpx
    mock_http.post(BASE + "/auth/login").respond(status_code=login)
    mock_http.get(BASE + "/torrents/info").respond(status_code=503)
    logout = mock_http.post(BASE + "/auth/logout").respond(status_code=204)
    with pytest.raises(httpx.HTTPStatusError) as exc:
        await qbittorrent_queue()
    assert logout.called == (login == 204)
    assert "private" not in str(exc.value)
