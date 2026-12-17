"""Correlate manager queue IDs with a selected download client."""
from typing import Literal

import os

import httpx
from mcp.types import ToolAnnotations

import config
from mcp_instance import mcp
from tools.common import _instance, _queue_records
from tools.nzbget import _groups
from tools.qbittorrent import _torrents
from tools.sabnzbd import _jobs


def _nzb_id(group, history):
    # Sonarr and Radarr prefer their own drone parameter over the numeric job ID.
    for param in group.get("Parameters") or []:
        if isinstance(param, dict) and param.get("Name") == "drone":
            return param.get("Value")
    return group.get("ID" if history else "NZBID")


async def _evidence(client, download):
    if client == "nzbget":
        for history in (False, True):
            for group in await _groups(history=history):
                job = _nzb_id(group, history)
                if job is not None and str(job) == download:
                    return {"view": "history" if history else "queue",
                            **{k: group.get(k) for k in ("Status", "Health", "RemainingSizeMB")}}
    elif client == "qbittorrent":
        result = await _torrents("all", 100, 0, torrent_hash=download)
        for row in result["items"]:
            if (row.get("hash") or "").lower() == download.lower():
                return {k: row.get(k) for k in ("state", "num_seeds", "progress", "dlspeed", "eta")}
    else:
        for view in ("queue", "history"):
            result = await _jobs(view, 100, 0, job_id=download)
            for row in result["items"]:
                if row.get("nzo_id") == download:
                    return {"view": view, "paused": result.get("paused"),
                            **{k: row.get(k) for k in ("status", "percentage", "timeleft")}}
    return None


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def stack_diagnose_download(
    service: Literal["sonarr", "radarr"], queue_id: int,
    client: Literal["qbittorrent", "sabnzbd", "nzbget"], instance: str | None = None,
) -> dict:
    """Match a manager queue ID against the selected client by download ID only.
    Choose the corresponding server. Filters qBittorrent and SAB by ID,
    checks NZBGet groups and history. No match does not establish absence."""
    tools = {"qbittorrent": "qbittorrent_queue", "sabnzbd": "sabnzbd_jobs", "nzbget": "nzbget_queue"}
    if service not in ("sonarr", "radarr") or queue_id <= 0 or client not in tools:
        raise ValueError("Choose a manager, positive queue ID and supported client")
    if config.MCP_ENABLED_SERVICES and not {service, client} <= config.MCP_ENABLED_SERVICES:
        raise ValueError("Service disabled")
    if {service + "_queue", tools[client]} & config.MCP_DISABLED_TOOLS:
        raise ValueError("Queue tool disabled")
    named = config.SONARR_INSTANCES if service == "sonarr" else config.RADARR_INSTANCES
    manager = _instance(service, config.ALL_SERVICES[service], named, instance)
    rows = await _queue_records(manager, "includeSeries" if service == "sonarr" else "includeMovie")
    row = next((r for r in rows if r.get("id") == queue_id), None)
    if row is None:
        return {"status": "queue_entry_not_seen"}
    result = {"managerStatus": row.get("status"), "trackedState": row.get("trackedDownloadState"),
              "client": client, "managerClient": row.get("downloadClient")}
    download = row.get("downloadId")
    if not isinstance(download, str) or not download.strip():
        return {**result, "status": "no_download_id"}
    expected = "torrent" if client == "qbittorrent" else "usenet"
    if row.get("protocol") in ("torrent", "usenet") and row["protocol"] != expected:
        return {**result, "status": "protocol_mismatch"}
    settings = ("URL", "API_KEY") if client == "sabnzbd" else ("URL", "USERNAME", "PASSWORD")
    if any(not os.getenv(f"{client.upper()}_{key}", "").strip() for key in settings):
        return {**result, "status": "client_not_configured"}
    try:
        evidence = await _evidence(client, download)
    except (httpx.HTTPError, ValueError, AttributeError, TypeError):
        return {**result, "status": "client_unavailable"}
    if evidence is None:
        return {**result, "status": "no_match_in_window", "next": "Verify the selected client and check older jobs."}
    state = str(evidence.get("state") or evidence.get("status") or evidence.get("Status")).lower()
    if state.startswith("deleted/"):
        advice = "Check the removal reason and duplicate history before retrying."
    elif state.startswith("failure") or state in ("failed", "error", "missingfiles"):
        advice = "Inspect the client failure and storage availability."
    elif (result["trackedState"] == "importBlocked" or state in ("completed", "uploading")
          or (client == "qbittorrent" and state.endswith("up")) or state.startswith("success/")):
        advice = "Check manager import messages and path mappings."
    elif evidence.get("paused") or state.startswith(("paused", "stopped")):
        advice = "Check client pause settings and scheduling."
    elif state == "stalleddl" and evidence.get("num_seeds") == 0:
        advice = "No connected seeds. Check peer availability and tracker connectivity."
    else:
        advice = "Compare remaining size and speed over time before inferring a stall."
    return {**result, "status": "matched", "evidence": evidence, "next": advice}
