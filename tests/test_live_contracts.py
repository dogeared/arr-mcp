"""Optional read-only contract tests. The normal suite uses no network."""
import os

import pytest

from arr_client import Arr
from tools import radarr, sonarr


@pytest.mark.parametrize("name,module,library", [
    ("sonarr", sonarr, "series"), ("radarr", radarr, "movies"),
])
async def test_live_contract(name, module, library, monkeypatch):
    prefix = f"ARR_TEST_{name.upper()}"
    url = os.getenv(prefix + "_URL")
    key = os.getenv(prefix + "_API_KEY")
    if not url and not key:
        pytest.skip(f"Set {prefix}_URL and {prefix}_API_KEY to run")
    if not url or not key:
        pytest.fail(f"Supply both {prefix} settings", pytrace=False)
    client = Arr(url, key, name=name)
    monkeypatch.setattr(module.config, name.upper(), client)
    status = await client.get("system/status")
    assert status["appName"].lower() == name and status["version"]
    for endpoint in ("queue", "blocklist"):
        page = await client.get(endpoint, params={"page": 1, "pageSize": 1})
        assert isinstance(page["records"], list)
        assert page["totalRecords"] >= len(page["records"])
        if endpoint == "queue":
            for row in page["records"]:
                assert "id" in row and "status" in row
                assert isinstance(row.get("statusMessages") or [], list)
    assert isinstance(await getattr(module, f"{name}_{library}")(), list)
    assert isinstance(await getattr(module, f"{name}_health")(), list)
    queue = await getattr(module, f"{name}_queue")()
    assert queue["count"] == len(queue["items"])
    profiles = await getattr(module, f"{name}_quality_profiles")()
    assert all(p["id"] and p["name"] for p in profiles)
