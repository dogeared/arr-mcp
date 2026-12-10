import httpx
import pytest

from server import _BearerAuth


async def _ok_app(scope, receive, send):
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": b"ok"})


async def _status(app, headers=None) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        return await c.get("/mcp", headers=headers or {})


async def test_valid_token_passes():
    r = await _status(_BearerAuth(_ok_app, "tok"), {"Authorization": "Bearer tok"})
    assert r.status_code == 200


@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer nope"}, {"Authorization": "tok"}, {"Authorization": "Bearer tok "}],
)
async def test_bad_or_missing_token_rejected(headers):
    r = await _status(_BearerAuth(_ok_app, "tok"), headers)
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"


async def test_empty_token_fails_closed():
    r = await _status(_BearerAuth(_ok_app, ""), {"Authorization": "Bearer "})
    assert r.status_code == 401


async def test_empty_token_allowed_only_when_opted_in():
    r = await _status(_BearerAuth(_ok_app, "", allow_unauthenticated=True))
    assert r.status_code == 200


async def test_non_http_scopes_pass_through():
    seen = []

    async def app(scope, receive, send):
        seen.append(scope["type"])

    await _BearerAuth(app, "tok")({"type": "lifespan"}, None, None)
    assert seen == ["lifespan"]


def test_server_app_is_wrapped_with_configured_token():
    import server

    assert isinstance(server.app, _BearerAuth)
    assert server.app.expected == b"Bearer test-token"
