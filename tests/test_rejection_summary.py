import pytest

from tools.common import _rejection_summary
from tools.radarr import radarr_explain_rejections
from tools.sonarr import sonarr_explain_rejections


@pytest.mark.parametrize("service,tool,key", [
    ("sonarr", sonarr_explain_rejections, "episodeId"),
    ("radarr", radarr_explain_rejections, "movieId"),
])
async def test_explain_full_search(mock_http, service, tool, key):
    route = mock_http.get(f"http://{service}.test/api/v3/release").respond(json=[
        {"rejected": True, "rejections": ["A", "B", "C", "D", "D"]},
        {"rejections": ["D"]}, {"rejected": False}, {"rejected": True}, {},
    ])
    result = await tool(7)
    assert route.calls.last.request.url.params[key] == "7" and len(mock_http.calls) == 1
    assert result["rejected"] == 3 and result["notRejected"] == 1 and result["unknown"] == 1
    assert result["reasons"][0] == {"reason": "D", "releases": 2}
    assert len(result["reasons"]) == 5


def test_reasons_are_bounded_and_sorted():
    assert _rejection_summary([])["total"] == 0
    out = _rejection_summary([{"rejections": list("ZYXWVUTSRQPONMLKJIHGFEDCBA")}])
    assert len(out["reasons"]) == 20 and out["omittedReasons"] == 6
    assert out["reasons"][0]["reason"] == "A"


def test_delay_is_identified_as_temporary():
    result = _rejection_summary([{"temporarilyRejected": True, "rejected": False}])
    assert result["temporarilyRejected"] == result["rejected"] == 1
    assert result["notRejected"] == 0
