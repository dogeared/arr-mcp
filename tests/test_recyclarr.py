import pytest

from tools.recyclarr import recyclarr_config


async def test_config_reports_counts_without_keys_or_paths(tmp_path, monkeypatch):
    path = tmp_path / "config.yml"
    monkeypatch.setenv("RECYCLARR_CONFIG", str(path))
    path.write_text("""
radarr:
  hd:
    base_url: http://private
    api_key: !secret private
    delete_old_custom_formats: true
    include: [{template: private}]
    quality_profiles: [{name: private}]
    custom_formats: [{trash_ids: [private]}]
sonarr:
  anime:
    api_key: private
""")
    result = await recyclarr_config()
    assert "private" not in str(result) and len(result["instances"]) == 2
    assert result["instances"][1] == {
        "service": "radarr", "instance": "hd", "profiles": 1, "customFormats": 1,
        "includes": 1, "deletesOldFormats": True,
    }


@pytest.mark.parametrize("source", ["radarr: [private", "private", "x" * 1048577])
async def test_bad_yaml_never_echoed(tmp_path, monkeypatch, source):
    path = tmp_path / "config.yml"
    path.write_text(source)
    monkeypatch.setenv("RECYCLARR_CONFIG", str(path))
    with pytest.raises(ValueError, match="Recyclarr") as exc:
        await recyclarr_config()
    assert "private" not in str(exc.value)


async def test_missing_config_and_non_lists(tmp_path, monkeypatch):
    monkeypatch.delenv("RECYCLARR_CONFIG", raising=False)
    with pytest.raises(ValueError, match="RECYCLARR_CONFIG"):
        await recyclarr_config()
    path = tmp_path / "config.yml"
    monkeypatch.setenv("RECYCLARR_CONFIG", str(path))
    with pytest.raises(ValueError, match="Recyclarr"):
        await recyclarr_config()
    path.write_text("sonarr: {empty: null, hd: {include: abcdefg}}")
    result = await recyclarr_config()
    assert len(result["instances"]) == 1 and result["instances"][0]["includes"] == 0
