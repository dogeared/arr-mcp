"""Structural guarantees over the whole tool surface."""
import pytest

import server

# Tools that change or delete things and therefore MUST preview by default.
GUARDED_KEYWORDS = ("delete", "remove", "grab", "edit", "add_series", "add_movie",
                    "update_request", "create_request", "retry_request", "download", "sync", "refresh", "release_profile")


@pytest.fixture
async def tools():
    return {t.name: t for t in await server.mcp.list_tools()}


async def test_expected_tool_families_registered(tools):
    prefixes = {"stack", "sonarr", "radarr", "prowlarr", "bazarr", "jellyseerr", "jellyfin", "qbittorrent", "sabnzbd", "lidarr", "tautulli", "nzbget", "cleanuparr", "plex", "emby", "recyclarr"}
    assert {name.split("_")[0] for name in tools} == prefixes
    assert len(tools) >= 70


async def test_every_tool_has_a_description(tools):
    missing = [n for n, t in tools.items() if not (t.description or "").strip()]
    assert missing == []


async def test_destructive_tools_default_to_preview(tools):
    offenders = []
    for name, t in tools.items():
        if not any(k in name for k in GUARDED_KEYWORDS):
            continue
        if name == "stack_diagnose_download":  # Inspects an existing job.
            assert t.annotations.readOnlyHint and not t.annotations.destructiveHint
            continue
        if name.endswith("_profiles"):  # e.g. sonarr_release_profiles is a read-only list
            continue
        props = t.inputSchema.get("properties", {})
        if "confirm" not in props or props["confirm"].get("default") is not False:
            offenders.append(name)
    assert offenders == [], f"write tools without confirm=False default: {offenders}"


async def test_annotations_match_documented_effects(tools):
    import re
    from pathlib import Path
    readme = (Path(__file__).parents[1] / "README.md").read_text()
    for name, tool in tools.items():
        row = re.search(rf"^\| `{name}` \|.*?\| (read|write|guarded write) \|", readme, re.M)
        assert row and tool.annotations, name
        read = row[1] == "read"
        assert tool.annotations.readOnlyHint is read, name
        if read or name in {"prowlarr_test_indexers", "radarr_add_tag", "sonarr_add_tag"}:
            assert tool.annotations.destructiveHint is False, name
        if any(word in name for word in ("delete", "remove", "clear", "edit")):
            assert tool.annotations.destructiveHint is True, name
