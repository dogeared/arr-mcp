import json

import pytest

from tools.jellyseerr import jellyseerr_create_request, jellyseerr_retry_request, jellyseerr_requests

URL = "http://jellyseerr.test/api/v1/request"


async def test_create_and_retry(mock_http):
    create = mock_http.post(URL).respond(status_code=201, json={"id": 2, "requestedBy": "private"})
    retry = mock_http.post(URL + "/2/retry").respond(json={"id": 2, "status": 2})
    preview = await jellyseerr_create_request("tv", 7, [2, 1, 1], True)
    assert (await jellyseerr_retry_request(2))["action"] == "preview"
    assert not mock_http.calls
    result = await jellyseerr_create_request("tv", 7, [2, 1, 1], True, True)
    assert result["requestId"] == 2 and "private" not in str(result)
    assert json.loads(create.calls.last.request.content) == preview["request"] == {
        "mediaType": "tv", "mediaId": 7, "seasons": [1, 2], "is4k": True,
    }
    assert (await jellyseerr_retry_request(2, True))["status"] == 2
    assert retry.call_count == 1


@pytest.mark.parametrize("args", [("tv", 7, []), ("tv", 7, [-1]), ("movie", 7, [1]), ("movie", 0, None)])
async def test_invalid_request(mock_http, args):
    with pytest.raises(ValueError):
        await jellyseerr_create_request(*args, confirm=True)
    assert not mock_http.calls


async def test_no_new_request_and_user_filter(mock_http):
    mock_http.post(URL).respond(status_code=202, json={"message": "No seasons available"})
    assert (await jellyseerr_create_request("tv", 1, [1], confirm=True))["action"] == "none"
    route = mock_http.get(URL).respond(json={"results": []})
    await jellyseerr_requests(requested_by=4)
    assert route.calls.last.request.url.params["requestedBy"] == "4"


async def test_retry_non_failed_request_is_not_success(mock_http):
    import httpx
    mock_http.post(URL + "/2/retry").respond(status_code=409)
    with pytest.raises(httpx.HTTPStatusError) as caught:
        await jellyseerr_retry_request(2, confirm=True)
    assert caught.value.response.status_code == 409 and len(mock_http.calls) == 1
