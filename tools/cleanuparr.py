"""Read-only Cleanuparr event summaries."""
from mcp.types import ToolAnnotations

import config
from mcp_instance import mcp
from tools.common import _require


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def cleanuparr_events(page: int = 1, limit: int = 30) -> dict:
    """Show Cleanuparr event types, strikes and cleanup reasons. Check isDryRun
    before inferring deletion. No event messages, client settings or logs."""
    if page < 1 or not 1 <= limit <= 100:
        raise ValueError("Use a positive page and limit 1–100")
    client = config._client("CLEANUPARR_URL", "CLEANUPARR_API_KEY", "api", name="Cleanuparr")
    data = await _require(client, "Cleanuparr").get("events", params={"page": page, "pageSize": limit})
    if not isinstance(data, dict) or not {"items", "page", "totalCount", "totalPages"} <= data.keys():
        raise ValueError("Unexpected Cleanuparr response. Check the events API version.")
    fields = ("id", "timestamp", "eventType", "severity", "itemTitle", "strikeCount",
              "deleteReason", "cleanReason", "removeFromClient", "isDryRun")
    return {
        "page": data["page"], "total": data["totalCount"], "totalPages": data["totalPages"],
        "items": [{key: item.get(key) for key in fields} for item in data["items"][:limit]],
    }
