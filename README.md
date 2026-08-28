# Arc Code Intelligence

Arc gives coding agents structural context for the current repository and authenticated search across your wider code estate.

## What You Get

- Cross-repository symbol, ownership, dependency, and impact search through `arc-cloud`
- Automatic publication of clean Cursor Cloud Agent workspaces through `arc-workspace`
- Optional deep local graph access through a separately installed `arc` server
- Guidance, a skill, a read-only subagent, and `/arc-context` for cross-repository work in Cursor

## Choose Your Setup

| Client | Install | Result |
| --- | --- | --- |
| Cursor | Install this plugin | Shared estate search plus automatic Cloud Agent publication |
| OpenCode | Add the hosted MCP server | Shared estate search |
| Either client | Add a local Arc server | Deep graph access to repositories on that machine |

`arc-cloud`, `arc-workspace`, and `arc` have different jobs:

- `arc-cloud` is the authenticated hosted estate. Cursor and OpenCode can query the same repositories here.
- `arc-workspace` runs only in Cursor Cloud Agents. It publishes a safe structural snapshot of the checked-out repository.
- `arc` is an optional local server. It provides deeper graph detail for repositories available on your machine.

## Cursor Setup

### 1. Add The Marketplace

Install the Cursor Agent CLI, sign in, then run:

```bash
cursor-agent plugin marketplace add https://github.com/tonycodes/arc-cursor-plugin
```

### 2. Install The Plugin

1. Open **Cursor -> Customize**.
2. Find **arc-code-intelligence** under `arc-marketplace`.
3. Choose **Add for myself** so the plugin is available across projects and to Cloud Agents.
4. Complete the Arc OAuth login when prompted.

No API key needs to be copied into Cursor or committed to a repository.

### 3. Verify Cursor

Start a fresh Cursor Cloud Agent in a repository with source files and ask:

```text
Report the Arc workspace synchronization status, then use Arc cloud to list repositories. Do not modify any files.
```

A healthy run transitions from `syncing` to `ok`. The repository should then appear as `ready` in Arc Cloud. A documentation-only repository can be healthy with zero symbols.

## OpenCode Setup

Add Arc Cloud to the global OpenCode config at `~/.config/opencode/opencode.json`:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "arc-cloud": {
      "type": "remote",
      "url": "https://agentcodelab.com/mcp",
      "enabled": true
    }
  }
}
```

Preserve the rest of your existing configuration. Then authenticate and verify the connection:

```bash
opencode mcp auth arc-cloud
opencode mcp list
```

`arc-cloud` should show `connected`. Quit and restart OpenCode after changing its configuration because running sessions do not reload MCP servers.

OpenCode can now query the same hosted estate as Cursor. OpenCode does not automatically publish its current workspace to Arc Cloud; use a local `arc` server for repositories on the OpenCode machine, or let Cursor Cloud publish clean workspace snapshots.

### Optional Local Arc Server

If `arc-cli` is installed, add a second OpenCode MCP entry for local repositories:

```json
{
  "mcp": {
    "arc": {
      "type": "local",
      "command": ["arc-cli", "serve", "--path", "/path/to/your/projects"],
      "enabled": true
    }
  }
}
```

Keep both entries enabled: use `arc` for local graph detail and `arc-cloud` for cross-repository estate context.

## How Cursor Cloud Publication Works

When a Cursor-managed Cloud Agent opens a clean Git worktree, `arc-workspace`:

1. Confirms the checkout is clean and its origin matches Cursor's workload identity claims.
2. Builds a structural graph with pinned `code-review-graph` tooling.
3. Publishes symbol metadata and size-limited dependency manifests using short-lived Cursor OIDC credentials.
4. Promotes the snapshot atomically, or aborts it on failure.

Publication powers estate search only. It does not create a hosted full graph shard or upload application source files. See [Security](SECURITY.md) for the exact data boundary.

## Status Reference

Workspace synchronization:

| Status | Meaning |
| --- | --- |
| `idle` | Bridge started; synchronization has not begun |
| `syncing` | Validation, graph construction, or upload is running |
| `ok` | The current revision was published or was already current |
| `error` | Validation, graph construction, authentication, or publication failed |
| `disabled` | Not running in a managed Cursor Cloud Agent environment |

Repository catalog:

| Status | Meaning |
| --- | --- |
| `ready` | A searchable last-good estate snapshot is available |
| `indexing` | Initial indexing or publication is still in progress |
| `stale` | Last-good context exists but may not match the latest revision |
| `error` | The latest indexing attempt failed; last-good data may still exist |

## Updating

Custom Cursor marketplaces currently pin installed plugins to a commit. To force an update:

1. Uninstall **arc-code-intelligence** in Cursor.
2. Run `cursor-agent plugin marketplace remove arc-marketplace`.
3. Run the marketplace `add` command from the Cursor setup section again.
4. Quit and reopen Cursor so Customize reloads the marketplace.
5. Reinstall the plugin **for myself**.

For OpenCode, the hosted MCP endpoint updates server-side. No client configuration change is required unless the URL changes.

## Troubleshooting

See [Troubleshooting](docs/troubleshooting.md) for OAuth failures, stale marketplace installs, Desktop-only `arc-workspace` errors, sync failures, and indexing-state guidance.

## Development

Validate the package and bridge:

```bash
python3 scripts/validate.py
python3 -m unittest discover -s tests -v
```

Report security issues privately to `me@tony.codes`.
