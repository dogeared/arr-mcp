import json
import logging

import pytest
from mcp.server.fastmcp.exceptions import ToolError

import config
from server import mcp


async def test_logging_opt_in_and_private(monkeypatch, caplog, mock_http):
    caplog.set_level(logging.INFO, logger="arr_mcp.calls")
    mock_http.get("http://sonarr.test/api/v3/series").respond(json=[{"title": "private"}])
    monkeypatch.setattr(config, "MCP_LOG_CALLS", False)
    await mcp.call_tool("sonarr_series", {})
    monkeypatch.setattr(config, "MCP_LOG_CALLS", True)
    await mcp.call_tool("sonarr_series", {"query": "private"})
    with pytest.raises(ToolError):
        await mcp.call_tool("private", {})
    with pytest.raises(ToolError):
        await mcp.call_tool("sonarr_delete_series", {})
    rows = [json.loads(r.message) for r in caplog.records if r.name == "arr_mcp.calls"]
    assert [(row["tool"], row["outcome"]) for row in rows] == [
        ("sonarr_series", "returned"), ("unknown", "exception"), ("sonarr_delete_series", "exception")]
    assert "private" not in str(rows) and all(row["elapsed_ms"] >= 0 for row in rows)
