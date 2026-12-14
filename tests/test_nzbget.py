import json

import pytest

from tools.nzbget import nzbget_queue


async def test_groups_and_rpc_error(mock_http, monkeypatch):
    monkeypatch.setenv("NZBGET_URL", "http://n.test/base/")
    monkeypatch.setenv("NZBGET_USERNAME", "user")
    monkeypatch.setenv("NZBGET_PASSWORD", "private")
    route = mock_http.post("http://n.test/base/jsonrpc").respond(json={
        "result": [{"NZBID": 1}, {"NZBID": 2, "Parameters": ["secret"]}],
    })
    result = await nzbget_queue(offset=1)
    req = route.calls.last.request
    assert json.loads(req.content)["method"] == "listgroups"
    assert "private" not in str(req.url) and req.headers["authorization"].startswith("Basic ")
    assert result["items"][0]["NZBID"] == 2 and "secret" not in str(result)
    route.respond(json={"error": {"message": "secret"}})
    with pytest.raises(ValueError, match="permissions"):
        await nzbget_queue()
    with pytest.raises(ValueError):
        await nzbget_queue(limit=-1)
    assert route.call_count == 2


async def test_credentials_in_url(mock_http, monkeypatch):
    monkeypatch.setenv("NZBGET_URL", "https://user:secret@host")
    monkeypatch.setenv("NZBGET_USERNAME", "u")
    monkeypatch.setenv("NZBGET_PASSWORD", "p")
    with pytest.raises(ValueError, match="credentials") as err:
        await nzbget_queue()
    assert not mock_http.calls and "secret" not in str(err.value)
