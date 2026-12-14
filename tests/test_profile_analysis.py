import pytest

from tools.radarr import radarr_analyze_quality_profile

URL = "http://radarr.test/api/v3/qualityprofile/3"


async def test_quality_groups_and_score_ceiling(mock_http):
    mock_http.get(URL).respond(json={
        "name": "HD", "upgradeAllowed": True, "cutoff": 1001,
        "items": [{"quality": {"name": "SD", "id": 1}, "allowed": False},
                  {"id": 1001, "name": "WEB", "allowed": True, "items": [{"quality": {"id": 3}}]}],
        "cutoffFormatScore": 200, "minFormatScore": 101, "formatItems": [
            {"name": "Bonus", "score": 100}, {"name": "Penalty", "score": -5},
            {"name": "Ignored", "score": 0},
        ],
    })
    out = await radarr_analyze_quality_profile(3)
    assert out["allowed"] == ["WEB"] and out["cutoff"] == "WEB"
    assert len(out["nonZeroScores"]) == 2 and len(out["warnings"]) == 2
    assert "minimum" in out["warnings"][1]


async def test_valid_quality_needs_no_warning(mock_http):
    mock_http.get(URL).respond(json={"cutoff": 2, "items": [
        {"quality": {"name": "HD", "id": 2}, "allowed": True}
    ], "upgradeAllowed": True, "minFormatScore": 0})
    assert (await radarr_analyze_quality_profile(3))["warnings"] == []
    with pytest.raises(ValueError):
        await radarr_analyze_quality_profile(0)
    assert len(mock_http.calls) == 1
