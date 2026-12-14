import httpx
import pytest

from arr_client import Arr


def test_url_with_prefix():
    a = Arr("http://h:1/", "k", api_prefix="/api/v3/")
    assert a._url("/series/1") == "http://h:1/api/v3/series/1"


def test_url_without_prefix_has_no_double_slash():
    a = Arr("http://jf:8096/", "k", api_prefix="", key_header="X-Emby-Token")
    assert a._url("System/Info") == "http://jf:8096/System/Info"


async def test_get_sends_api_key_header_and_params(mock_http):
    route = mock_http.get("http://h/api/v3/series").respond(json=[{"id": 1}])
    a = Arr("http://h", "secret")
    assert await a.get("series", params={"x": "1"}) == [{"id": 1}]
    req = route.calls.last.request
    assert req.headers["X-Api-Key"] == "secret"
    assert req.url.params["x"] == "1"


async def test_custom_key_header(mock_http):
    route = mock_http.get("http://b/api/system/status").respond(json={})
    await Arr("http://b", "k", api_prefix="api", key_header="X-API-KEY").get("system/status")
    assert route.calls.last.request.headers["X-API-KEY"] == "k"


async def test_post_empty_body_returns_empty_dict(mock_http):
    mock_http.post("http://h/api/v3/command").respond(status_code=201, content=b"")
    assert await Arr("http://h", "k").post("command", json={"name": "X"}) == {}


async def test_put_returns_json(mock_http):
    mock_http.put("http://h/api/v3/series/1").respond(json={"id": 1, "ok": True})
    assert await Arr("http://h", "k").put("series/1", json={"id": 1}) == {"id": 1, "ok": True}


async def test_post_form_is_form_encoded(mock_http):
    route = mock_http.post("http://b/api/x").respond(content=b"")
    await Arr("http://b", "k", api_prefix="api").post_form("x", data={"a": "1"})
    req = route.calls.last.request
    assert req.headers["content-type"].startswith("application/x-www-form-urlencoded")
    assert req.content == b"a=1"


async def test_patch_form(mock_http):
    route = mock_http.patch("http://b/api/subtitles").respond(content=b"")
    await Arr("http://b", "k", api_prefix="api").patch_form("subtitles", data={"action": "sync"})
    assert route.called


async def test_post_raw_sends_no_body(mock_http):
    route = mock_http.post("http://p/api/v1/indexer/testall").respond(json=[])
    await Arr("http://p", "k", api_prefix="api/v1").post_raw("indexer/testall")
    assert route.calls.last.request.content == b""


async def test_delete_returns_status_code(mock_http):
    mock_http.delete("http://h/api/v3/series/1").respond(status_code=200)
    assert await Arr("http://h", "k").delete("series/1", params={"deleteFiles": "false"}) == 200


async def test_http_error_raises(mock_http):
    mock_http.get("http://h/api/v3/series").respond(status_code=401)
    with pytest.raises(httpx.HTTPStatusError):
        await Arr("http://h", "k").get("series")


async def test_ping_true_and_false(mock_http):
    mock_http.get("http://up/api/v3/system/status").respond(json={})
    mock_http.get("http://down/api/v3/system/status").mock(side_effect=httpx.ConnectError("x"))
    assert await Arr("http://up", "k").ping() is True
    assert await Arr("http://down", "k").ping() is False


async def test_ping_uses_custom_status_path(mock_http):
    route = mock_http.get("http://js/api/v1/status").respond(json={})
    assert await Arr("http://js", "k", api_prefix="api/v1", status_path="status").ping()
    assert route.called


async def test_pool_lifetime_and_request_timeouts(mock_http):
    import config
    from server import _service_clients
    client = config.SONARR
    route = mock_http.post("http://sonarr.test/api/v3/command").respond(json={})
    with pytest.raises(RuntimeError, match="shutdown"):
        async with _service_clients():
            pool = client._pool
            assert pool is not config.RADARR._pool and not pool.is_closed
            await client.post_raw("command", timeout=120)
            await client.post("command")
            assert client._pool is pool
            assert [c.request.extensions["timeout"]["read"] for c in route.calls] == [120, 30]
            raise RuntimeError("shutdown")
    assert pool.is_closed and client._pool is None and config.RADARR._pool is None


async def test_pool_reuses_real_connection():
    import asyncio

    connections = []
    finished = asyncio.Event()

    async def serve(reader, writer):
        connections.append(writer)
        try:
            while await reader.readline():
                await reader.readuntil(b"\r\n\r\n")
                writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}")
                await writer.drain()
        finally:
            writer.close()
            finished.set()

    async with await asyncio.start_server(serve, "127.0.0.1", 0) as server:
        client = Arr(f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}", "fake")
        async with client.lifespan():
            await client.get("one")
            await client.get("two")
            assert len(connections) == 1
        await asyncio.wait_for(finished.wait(), 2)


async def test_pool_does_not_replay_cookies(mock_http):
    client = Arr("http://h", "key")
    route = mock_http.get("http://h/api/v3/status").respond(json={}, headers={"Set-Cookie": "session=a"})
    async with client.lifespan():
        await client.get("status")
        await client.get("status")
    assert "cookie" not in route.calls.last.request.headers
