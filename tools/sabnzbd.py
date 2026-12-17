"""Read-only SABnzbd queue and job history."""
import os
from typing import Literal

import httpx
from mcp.types import ToolAnnotations

from mcp_instance import mcp


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def sabnzbd_jobs(
    view: Literal["queue", "history"] = "queue", limit: int = 30, offset: int = 0,
) -> dict:
    """Inspect SABnzbd progress or recent job outcomes. Match nzo_id to the
    manager download ID. Omits paths, URLs and detailed logs."""
    return await _jobs(view, limit, offset)


async def _jobs(view, limit, offset, *, job_id=None):
    url = os.getenv("SABNZBD_URL", "").strip().rstrip("/")
    key = os.getenv("SABNZBD_API_KEY", "").strip()
    if not url or not key:
        raise ValueError("Configure SABNZBD_URL and SABNZBD_API_KEY")
    if view not in ("queue", "history") or not 1 <= limit <= 100 or offset < 0:
        raise ValueError("Choose queue or history, limit 1–100 and a non-negative offset")
    # SAB accepts form parameters. Keep the key out of request URLs and logs.
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.post(url + "/api", data={
            **({"nzo_ids": job_id} if job_id else {}),
            "mode": view, "apikey": key, "output": "json", "start": offset, "limit": limit,
        })
        response.raise_for_status()
        data = response.json()
    if view not in data:
        raise ValueError("SABnzbd did not return jobs. Check the API key and permissions.")
    section = data[view]
    fields = ("nzo_id", "name", "filename", "status", "category", "percentage", "timeleft", "size")
    return {
        "view": view, **({"paused": section.get("paused")} if view == "queue" else {}),
        "items": [{k: row[k] for k in fields if k in row} for row in (section.get("slots") or [])[:limit]],
    }
