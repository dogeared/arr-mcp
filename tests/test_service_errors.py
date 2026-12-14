import json

import httpx
import pytest
from mcp.server.fastmcp.exceptions import ToolError

from server import mcp


@pytest.mark.parametrize("status,reason,retry", [
    (401, "authentication", False), (403, "permission", False), (404, "not_found", False),
    (429, "rate_limited", True), (503, "http_error", True),
])
async def test_http_error_at_mcp_boundary(mock_http, status, reason, retry):
    mock_http.get("http://radarr.test/api/v3/movie").respond(status_code=status, text="private")
    with pytest.raises(ToolError) as err:
        await mcp.call_tool("radarr_movies", {})
    assert json.loads(str(err.value)) == {"status": status, "category": reason, "retryable": retry}


async def test_ambiguous_write_does_not_invite_retry(mock_http):
    route = mock_http.post("http://radarr.test/api/v3/command").mock(side_effect=httpx.ReadTimeout("private"))
    with pytest.raises(ToolError) as err:
        await mcp.call_tool("radarr_search_movies", {"movie_ids": [1]})
    assert json.loads(str(err.value)) == {"status": None, "category": "timeout", "retryable": False}
    assert route.call_count == 1


@pytest.mark.parametrize("error,retryable", [
    (httpx.ConnectError, True), (httpx.UnsupportedProtocol, False), (httpx.DecodingError, False),
    (httpx.TooManyRedirects, False),
])
def test_only_transient_requests_retry(error, retryable):
    from mcp_instance import _service_error
    exc = error("failed", request=httpx.Request("GET", "http://test"))
    assert _service_error(exc)["retryable"] is retryable


async def test_write_503(mock_http):
    mock_http.post("http://radarr.test/api/v3/command").respond(status_code=503)
    with pytest.raises(ToolError) as err:
        await mcp.call_tool("radarr_search_movies", {"movie_ids": [1]})
    assert not json.loads(str(err.value))["retryable"]


async def test_http_error_with_secret_in_message_is_still_classified(mock_http):
    # The redaction wrapper must not turn HTTP failures into plain ValueErrors,
    # or the classification (which never includes the URL) would be skipped.
    import config
    mock_http.get("http://radarr.test/api/v3/movie").mock(
        side_effect=httpx.ConnectError(f"failed apikey={config.RADARR.key}"))
    with pytest.raises(ToolError) as err:
        await mcp.call_tool("radarr_movies", {})
    assert config.RADARR.key not in str(err.value)
    assert json.loads(str(err.value)) == {"status": None, "category": "connection", "retryable": True}
