"""Local Recyclarr configuration summary. No command execution or secret expansion."""
import os
from pathlib import Path

from mcp.types import ToolAnnotations

from mcp_instance import mcp


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def recyclarr_config() -> dict:
    """Inspect one operator-selected Recyclarr YAML file. Count directly declared
    profiles, custom formats and includes. Does not follow includes, run a sync,
    resolve secrets, or establish whether the last sync succeeded."""
    path = os.getenv("RECYCLARR_CONFIG", "").strip()
    if not path:
        raise ValueError("Set RECYCLARR_CONFIG to a read-only Recyclarr YAML file.")
    import yaml

    def count(entry):
        return len(entry) if isinstance(entry, list) else 0

    try:
        source = Path(path)
        if not source.is_file():
            raise ValueError
        with source.open("rb") as handle:
            raw = handle.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise ValueError
        # Read scalar strings only, including !secret and !env references.
        data = yaml.load(raw, Loader=yaml.BaseLoader)
        results = []
        for service in ("sonarr", "radarr"):
            for name, instance in (data.get(service) or {}).items():
                if not isinstance(instance, dict):
                    continue
                results.append({
                    "service": service, "instance": name,
                    "profiles": count(instance.get("quality_profiles") or []),
                    "customFormats": count(instance.get("custom_formats") or []),
                    "includes": count(instance.get("include") or []),
                    "deletesOldFormats": instance.get("delete_old_custom_formats", "false").lower() == "true",
                })
    except (OSError, ValueError, TypeError, AttributeError, RecursionError, yaml.YAMLError):
        # YAML parse exceptions can contain entire lines with plain text API keys.
        raise ValueError("Check the Recyclarr file, YAML structure and 1 MiB size limit.") from None
    return {"instances": results}
