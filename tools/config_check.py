"""Read-only configuration checks for core services."""
import asyncio
import os
from pathlib import PurePosixPath, PureWindowsPath

import httpx
from mcp.types import ToolAnnotations

import config
from mcp_instance import mcp
from tools.common import _probe


def _path(value):
    return PureWindowsPath(value) if PureWindowsPath(value).drive else PurePosixPath(value)


async def _check(name, client):
    if client is None:
        prefix = name.upper()
        fields = [prefix + suffix for suffix in ("_URL", "_API_KEY")]
        missing = [key for key in fields if not os.getenv(key, "").strip()]
        if len(missing) == 1:
            return {"status": "incomplete", "missing": missing}
        return {"status": "not_configured"}
    result = await _probe(client)
    if result["status"] != "up" or name not in ("sonarr", "radarr"):
        return result
    try:
        library_tool = "sonarr_series" if name == "sonarr" else "radarr_movies"
        if {library_tool, name + "_root_folders"} & config.MCP_DISABLED_TOOLS:
            return {**result, "pathCheck": "disabled"}
        roots = await client.get("rootfolder")
        items = await client.get("series" if name == "sonarr" else "movie")
        if not isinstance(roots, list) or not isinstance(items, list):
            raise ValueError("Expected lists")
        paths = [_path(root["path"]) for root in roots if root.get("path")]
        library = [_path(item["path"]) for item in items if item.get("path")]
        result.update({
            "rootCount": len(roots), "duplicateRoots": len(paths) - len(set(paths)),
            "inaccessibleRoots": sum(root.get("accessible") is False for root in roots),
            "unknownRootPaths": len(roots) - len(paths), "unknownItemPaths": len(items) - len(library),
            "outsideRoots": sum(not any(path.is_relative_to(root) for root in paths) for path in library),
        })
    except (httpx.HTTPError, ValueError, TypeError, AttributeError):
        result["pathCheck"] = "unavailable"
    return result


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def stack_config_check() -> dict:
    """Check core service URL/key pairs and reachability. For default Sonarr and
    Radarr fetch full libraries and compare paths to configured roots lexically. Review mismatches
    before acting, as mounts and symlinks can differ. No credentials or paths returned."""
    services = {name: client for name, client in config.ALL_SERVICES.items()
                if not config.MCP_ENABLED_SERVICES or name in config.MCP_ENABLED_SERVICES}
    checks = await asyncio.gather(*(_check(name, client) for name, client in services.items()))
    return dict(zip(services, checks))
