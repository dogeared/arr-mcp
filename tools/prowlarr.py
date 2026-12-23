"""Prowlarr (Indexers) tools."""
from __future__ import annotations

import ipaddress
from typing import Annotated, Any, Optional
from urllib.parse import urlsplit

from pydantic import Field
from mcp.types import ToolAnnotations
from mcp_instance import mcp

import config
from tools.common import _require


# ============================================================================
# PROWLARR (Indexers) — existing tools
# ============================================================================
@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def prowlarr_health() -> list[dict]:
    """Prowlarr health-check warnings/errors. Empty list means healthy."""
    return await _require(config.PROWLARR, "Prowlarr").get("health")


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def prowlarr_indexers() -> list[dict]:
    """List configured indexers with their enabled state."""
    data = await _require(config.PROWLARR, "Prowlarr").get("indexer")
    return [
        {
            "id": i.get("id"),
            "name": i.get("name"),
            "enable": i.get("enable"),
            "protocol": i.get("protocol"),
            "priority": i.get("priority"),
        }
        for i in data
    ]


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False))
async def prowlarr_test_indexers() -> dict:
    """Test every configured indexer and report which pass vs fail.

    Runs live connectivity tests against all indexers. Changes no config. Returns each
    indexer's name, whether it passed, and any error messages — use this to see
    WHY an indexer flagged in prowlarr_health is failing (dead domain, Cloudflare
    challenge, auth, etc.) before deciding to fix or disable it.
    """
    client = _require(config.PROWLARR, "Prowlarr")
    idx = await client.get("indexer")
    names = {i.get("id"): i.get("name") for i in idx}
    results = await client.post_raw("indexer/testall", timeout=120.0)
    out = []
    for r in results or []:
        failures = [
            (f.get("errorMessage") or f.get("propertyName") or "").strip()
            for f in (r.get("validationFailures") or [])
        ]
        out.append(
            {
                "id": r.get("id"),
                "name": names.get(r.get("id"), r.get("id")),
                "ok": bool(r.get("isValid")),
                "errors": [f for f in failures if f],
            }
        )
    return {"tested": len(out), "failing": sum(1 for r in out if not r["ok"]), "results": out}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True))
async def prowlarr_set_indexer(indexer_id: int, enable: bool) -> dict:
    """Enable or disable ONE indexer by id (ids from prowlarr_indexers).

    WRITE ACTION, fully reversible — flips just this indexer's `enable` flag via
    Prowlarr's bulk editor. Use to disable a chronically-dead indexer (so it stops
    adding failures/latency to every search) or re-enable one after a fix.
    """
    client = _require(config.PROWLARR, "Prowlarr")
    idx = await client.get(f"indexer/{indexer_id}")            # full resource
    idx["enable"] = enable
    updated = await client.put(f"indexer/{indexer_id}", json=idx)
    body = updated if isinstance(updated, dict) and updated else idx
    return {
        "id": body.get("id"),
        "name": body.get("name"),
        "enable": body.get("enable"),
        "action": "enabled" if enable else "disabled",
    }


# ============================================================================
# PROWLARR (Indexers) — new management tools
# ============================================================================
# Prowlarr's `privacy` tag can't be trusted (most Cardigann definitions tag
# passkeys, cookies, API keys and passwords `normal`), and neither can a field's
# declared type on its own. So a value is shown only when both the field type
# and the value's Python type can't hold free text. A baseUrl is reduced to its
# http(s) origin, because a URL path can carry a feed key.
_SHOWN_FIELD_TYPES = {"number", "checkbox", "select"}
_URL_FIELD_NAMES = {"baseUrl"}


def _url_origin(value: Any) -> str | None:
    # urlsplit silently strips tab, CR and LF, which would glue a secret onto
    # the host, so reject them (and anything else unprintable) up front.
    if not isinstance(value, str) or any(c.isspace() or not c.isprintable() for c in value):
        return None
    try:
        u = urlsplit(value)
        port = u.port  # raises ValueError on a non-numeric or out-of-range port
    except ValueError:  # also a malformed netloc, e.g. an unclosed IPv6 bracket
        return None
    scheme = u.scheme.lower()
    if scheme not in ("http", "https") or not u.hostname or "@" in u.netloc:
        return None
    # Rebuild from checked parts only; never echo the raw netloc.
    if u.netloc.startswith("["):
        host = u.netloc[1:].partition("]")[0]
        if "%" in host:  # zone id
            return None
        try:
            ipaddress.IPv6Address(host)  # also rejects IPvFuture
        except ValueError:
            return None
        host = f"[{host}]"
    else:
        host = u.netloc.partition(":")[0]
        if not all(c.isalnum() or c in ".-_" for c in host):
            return None
    return f"{scheme}://{host}" + (f":{port}" if port is not None else "")


def _is_option_id(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _shown_value(field: dict) -> Any:
    value = field.get("value")
    if value is None or value == "":
        return value
    if str(field.get("privacy", "")).lower() != "normal":
        return "<redacted>"
    if field.get("name") in _URL_FIELD_NAMES:
        origin = _url_origin(value)
        return origin if origin is not None else "<redacted>"
    ftype = str(field.get("type", "")).lower()
    if ftype not in _SHOWN_FIELD_TYPES:
        return "<redacted>"
    if ftype == "number":
        ok = isinstance(value, (int, float)) and not isinstance(value, bool)
    elif ftype == "checkbox":
        ok = isinstance(value, bool)
    else:  # select: one option id, or a list of them for a multi-select
        ok = all(_is_option_id(v) for v in (value if isinstance(value, list) else [value]))
    return value if ok else "<redacted>"


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def prowlarr_indexer_detail(indexer_id: int) -> dict:
    """Full detail for one indexer (READ-ONLY): id, name, enable, protocol,
    priority, and a brief view of its configured fields (name -> value).
    Values are shown only for fields tagged `privacy: normal` that are number,
    checkbox or select fields holding a number, true/false, or option id(s),
    and for a baseUrl (any field type), reduced to its scheme://host[:port]
    origin, only when it is an http or https URL with no credentials.
    Every other field reads "<redacted>". Unset fields show as empty (null or
    "")."""
    i = await _require(config.PROWLARR, "Prowlarr").get(f"indexer/{indexer_id}")
    fields = {
        f.get("name"): _shown_value(f)
        for f in (i.get("fields") or [])
        if f.get("name") is not None
    }
    return {
        "id": i.get("id"),
        "name": i.get("name"),
        "enable": i.get("enable"),
        "protocol": i.get("protocol"),
        "priority": i.get("priority"),
        "fields": fields,
    }


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def prowlarr_search(query: str, limit: Annotated[int, Field(ge=1, le=1000)] = 30) -> dict:
    """Search across all enabled indexers via Prowlarr (READ-ONLY).

    Returns brief release rows (title, indexer, size, seeders, protocol, guid).
    Handy for confirming an indexer actually returns results for a term.
    """
    if not 1 <= limit <= 1000:
        raise ValueError("Use limit from 1 to 1000")
    client = _require(config.PROWLARR, "Prowlarr")
    data = await client.get("search", params={"query": query})
    results = data if isinstance(data, list) else data.get("records", [])
    out = []
    for r in results[:limit]:
        out.append(
            {
                "title": r.get("title"),
                "indexer": r.get("indexer"),
                "sizeGB": round((r.get("size") or 0) / (1024 ** 3), 2),
                "seeders": r.get("seeders"),
                "protocol": r.get("protocol"),
                "guid": r.get("guid"),
            }
        )
    return {"count": len(out), "results": out}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True))
async def prowlarr_delete_indexer(indexer_id: int, confirm: bool = False) -> dict:
    """Delete an indexer from Prowlarr by id.

    GUARDED WRITE. With confirm=False (default) deletes NOTHING — returns a preview
    (id, name). Re-call with confirm=True to DELETE indexer/{id}. Prefer
    prowlarr_set_indexer(enable=False) if you only want to disable it.
    """
    client = _require(config.PROWLARR, "Prowlarr")
    i = await client.get(f"indexer/{indexer_id}")
    preview = {"id": indexer_id, "name": i.get("name")}
    if not confirm:
        preview["action"] = "preview"
        preview["note"] = "Nothing deleted. Re-call with confirm=True to delete this indexer."
        return preview
    status = await client.delete(f"indexer/{indexer_id}")
    return {**preview, "action": "deleted", "deleteHttpStatus": status}
