"""Storage reported by the default media managers."""
import asyncio

import httpx
from mcp.types import ToolAnnotations

import config
from mcp_instance import _service_error, mcp


async def _usage(client, endpoint):
    if client is None:
        return {"status": "not_configured"}
    try:
        roots = await client.get("rootfolder")
        library = await client.get(endpoint)
        if not isinstance(roots, list) or not isinstance(library, list):
            return {"status": "invalid_response"}
        sizes = [
            (item.get("statistics") or {}).get("sizeOnDisk") if endpoint == "series"
            else item.get("sizeOnDisk")
            for item in library
        ]
        known = [size for size in sizes if type(size) is int and size >= 0]
        return {
            "status": "ok", "knownLibraryBytes": sum(known),
            "itemsWithoutSize": len(sizes) - len(known),
            "roots": [{k: root.get(k) for k in ("path", "accessible", "freeSpace")} for root in roots],
        }
    except httpx.HTTPError as exc:
        return {"status": "unavailable", "reason": _service_error(exc)["category"]}
    except (ValueError, AttributeError, TypeError):
        return {"status": "invalid_response"}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def stack_storage() -> dict:
    """Report default Sonarr and Radarr library bytes and freeSpace in bytes per root.
    Do not add free space across roots. They may share a filesystem."""
    tv, movies = await asyncio.gather(_usage(config.SONARR, "series"), _usage(config.RADARR, "movie"))
    return {"sonarr": tv, "radarr": movies}
