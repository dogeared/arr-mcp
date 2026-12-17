import pytest

import config
from tools.common import stack_diagnose_import, stack_diagnose_missing


@pytest.mark.parametrize("service,kind", [("sonarr", "episode"), ("radarr", "movie")])
async def test_diagnosis_uses_one_manager(mock_http, monkeypatch, service, kind):
    from arr_client import Arr
    client = Arr(f"http://{service}-hd.test", "key")
    monkeypatch.setattr(config, service.upper() + "_INSTANCES", {"hd": client})
    monkeypatch.setitem(config.ALL_SERVICES, service, None)
    monkeypatch.setattr(config, "PROWLARR", None)
    base = f"http://{service}-hd.test/api/v3/"
    mock_http.get(base + kind + "/1").respond(json={"id": 1})
    mock_http.get(base + "health").respond(json=[])
    mock_http.get(base + "queue").respond(json=[{"id": 9, kind + "Id": 1, "downloadId": "x"}])
    history = mock_http.get(base + "history").respond(json=[])
    assert (await stack_diagnose_missing(kind, 1, "hd"))["queueIds"] == [9]
    assert (await stack_diagnose_import(service, 9, "hd"))["item"]["id"] == 9
    assert history.called
    with pytest.raises(ValueError, match="No default"):
        await stack_diagnose_missing(kind, 1)
    with pytest.raises(ValueError, match="Unknown"):
        await stack_diagnose_import(service, 9, "typo")


async def test_named_manager_respects_service_filter(mock_http, monkeypatch):
    monkeypatch.setattr(config, "MCP_ENABLED_SERVICES", {"radarr"})
    monkeypatch.setattr(config, "SONARR_INSTANCES", {"hd": config.SONARR})
    with pytest.raises(ValueError, match="disabled"):
        await stack_diagnose_missing("episode", 1, "hd")
    assert not mock_http.calls
