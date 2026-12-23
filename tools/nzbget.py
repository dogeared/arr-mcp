"""Read-only NZBGet JSON-RPC queue."""
import os

import httpx
from mcp.types import ToolAnnotations

from mcp_instance import mcp


async def _groups(*, history=False) -> list[dict]:
    url = os.getenv("NZBGET_URL", "").strip().rstrip("/")
    user = os.getenv("NZBGET_USERNAME", "")
    password = os.getenv("NZBGET_PASSWORD", "")
    if not (url and user and password):
        raise ValueError("Set NZBGET_URL, NZBGET_USERNAME and NZBGET_PASSWORD")
    if httpx.URL(url).userinfo:
        raise ValueError("Keep credentials out of NZBGET_URL")
    async with httpx.AsyncClient(auth=(user, password), timeout=15) as client:
        response = await client.post(url + "/jsonrpc", json={
            "method": "history" if history else "listgroups", "params": [], "id": 1})
        response.raise_for_status()
        try:
            data = response.json()
        except ValueError:
            raise ValueError("NZBGet did not return JSON. Check NZBGET_URL.") from None
    if not isinstance(data, dict) or data.get("error") or not isinstance(data.get("result"), list):
        raise ValueError("NZBGet could not list download groups. Check RPC permissions.")
    return data["result"]


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def nzbget_queue(limit: int = 30, offset: int = 0) -> dict:
    """Inspect NZBGet groups with remaining sizes in MB. Health is per mille (1000 means 100%). Omits paths, URLs and parameters."""
    if not 1 <= limit <= 100 or offset < 0:
        raise ValueError("Use limit 1–100 and a non-negative offset")
    groups = await _groups()
    fields = ("NZBID", "NZBName", "Status", "Category", "FileSizeMB", "RemainingSizeMB", "Health")
    return {"total": len(groups), "items": [
        {k: group.get(k) for k in fields} for group in groups[offset:offset + limit]
    ]}
