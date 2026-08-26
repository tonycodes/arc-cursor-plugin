#!/usr/bin/env python3
"""Small offline validator for the Arc Cursor plugin package."""

from __future__ import annotations

import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / ".cursor-plugin" / "plugin.json"
NAME_PATTERN = re.compile(r"^[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?$")


def main() -> None:
    manifest = json.loads(MANIFEST.read_text())
    name = manifest.get("name", "")
    if not NAME_PATTERN.fullmatch(name):
        raise SystemExit("plugin name must be lowercase kebab-case")
    if not re.fullmatch(r"\d+\.\d+\.\d+", manifest.get("version", "")):
        raise SystemExit("plugin version must be semantic x.y.z")

    mcp = json.loads((ROOT / "mcp.json").read_text())
    arc = (mcp.get("mcpServers") or {}).get("arc-cloud") or {}
    if arc.get("url") != "https://agentcodelab.com/mcp":
        raise SystemExit("Arc MCP must use the production HTTPS endpoint")
    if "headers" in arc or "env" in arc:
        raise SystemExit("Arc uses OAuth discovery; do not embed credentials")

    required = [
        ROOT / "rules" / "arc-estate-awareness.mdc",
        ROOT / "skills" / "arc-estate-context" / "SKILL.md",
        ROOT / "agents" / "estate-explorer.md",
        ROOT / "commands" / "arc-context.md",
        ROOT / manifest["logo"],
    ]
    missing = [str(path.relative_to(ROOT)) for path in required if not path.is_file()]
    if missing:
        raise SystemExit("missing plugin files: " + ", ".join(missing))
    print("Arc Cursor plugin is valid")


if __name__ == "__main__":
    main()
