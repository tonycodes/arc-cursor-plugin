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
    for path in (
        ROOT / ".cursor-plugin" / "marketplace.json",
        ROOT / ".claude-plugin" / "marketplace.json",
    ):
        marketplace = json.loads(path.read_text())
        plugins = marketplace.get("plugins") or []
        if not any(
            plugin.get("name") == name and plugin.get("source") == "./"
            for plugin in plugins
        ):
            raise SystemExit(f"{path.parent.name} marketplace does not expose {name}")

    mcp = json.loads((ROOT / "mcp.json").read_text())
    arc = (mcp.get("mcpServers") or {}).get("arc-cloud") or {}
    if arc.get("url") != "https://agentcodelab.com/mcp":
        raise SystemExit("Arc MCP must use the production HTTPS endpoint")
    if "headers" in arc or "env" in arc:
        raise SystemExit("Arc uses OAuth discovery; do not embed credentials")

    workspace = (mcp.get("mcpServers") or {}).get("arc-workspace") or {}
    if workspace.get("type") != "stdio":
        raise SystemExit("Arc workspace bridge must use stdio transport")
    if workspace.get("command") != "python3":
        raise SystemExit("Arc workspace bridge must use python3")
    args = workspace.get("args") or []
    if len(args) != 2 or args[0] != "-c":
        raise SystemExit("Arc workspace bridge must use the Python launcher")
    launcher = args[1]
    if "raw.githubusercontent.com/tonycodes/arc-cursor-plugin/" not in launcher:
        raise SystemExit("Arc workspace bridge must use the pinned public source")
    if "hashlib.sha256(d).hexdigest()" not in launcher:
        raise SystemExit("Arc workspace bridge launcher must verify source integrity")
    if "cwd" in workspace:
        raise SystemExit("Arc workspace bridge must inherit the project directory")
    if workspace.get("env") != {"ARC_WORKSPACE_ROOT": "${workspaceFolder}"}:
        raise SystemExit("Arc workspace bridge must receive the current project directory")

    required = [
        ROOT / "rules" / "arc-estate-awareness.mdc",
        ROOT / "skills" / "arc-estate-context" / "SKILL.md",
        ROOT / "agents" / "estate-explorer.md",
        ROOT / "commands" / "arc-context.md",
        ROOT / "scripts" / "arc_workspace_bridge.py",
        ROOT / ".cursor-plugin" / "marketplace.json",
        ROOT / ".claude-plugin" / "marketplace.json",
        ROOT / manifest["logo"],
    ]
    missing = [str(path.relative_to(ROOT)) for path in required if not path.is_file()]
    if missing:
        raise SystemExit("missing plugin files: " + ", ".join(missing))
    print("Arc Cursor plugin is valid")


if __name__ == "__main__":
    main()
