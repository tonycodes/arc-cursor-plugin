# Troubleshooting Arc Code Intelligence

## Cursor Cannot Find The Plugin

Refresh the user marketplace and restart Cursor:

```bash
cursor-agent plugin marketplace remove arc-marketplace
cursor-agent plugin marketplace add https://github.com/tonycodes/arc-cursor-plugin
```

Then quit and reopen Cursor before searching Customize again. Install the plugin **for myself**, not only for a specific project, if Cloud Agents need it across repositories.

## Cursor Installed An Older Version

Installed user-marketplace plugins are pinned to a commit. Running `marketplace update` refreshes marketplace metadata but may not replace an already installed plugin.

1. Uninstall the plugin.
2. Remove and re-add `arc-marketplace` with the commands above.
3. Restart Cursor.
4. Reinstall the plugin.

The installed cache is normally under `~/.cursor/plugins/cache/arc-marketplace/arc-code-intelligence/`. Its final directory name is the pinned commit.

## OAuth Needs Authentication

### Cursor

Open **Customize**, select `arc-cloud`, and start authentication again. Cursor Desktop normally uses `http://localhost:8787/callback`; Cloud Agents use Cursor's hosted callback.

If Desktop authentication never returns, check whether another process owns port `8787`:

```bash
lsof -nP -iTCP:8787 -sTCP:LISTEN
```

Stop or reconfigure the conflicting local service, then retry. Do not expose the callback port publicly.

### OpenCode

Run:

```bash
opencode mcp auth arc-cloud
opencode mcp debug arc-cloud
opencode mcp list
```

OpenCode stores its OAuth tokens in `~/.local/share/opencode/mcp-auth.json`. Do not commit that file. If authentication is corrupted, run `opencode mcp logout arc-cloud` and authenticate again.

## `arc-workspace` Fails On Cursor Desktop

`arc-workspace` is a Cursor Cloud publication bridge. It is not needed for normal Desktop work. Desktop users need `arc-cloud` for hosted estate search and can optionally run a local `arc` server.

An error such as `spawn python3 ENOENT` on Desktop does not prevent `arc-cloud` from working. In a managed Cloud Agent, the bridge should expose `arc_workspace_sync_status` and transition from `syncing` to `ok`.

## Workspace Sync Returns `error`

Check these conditions:

- The agent is a managed Cursor Cloud Agent, not a local Cursor session.
- The repository has an `origin` remote matching Cursor's workload identity claims.
- The worktree is clean before and after graph construction.
- The Cloud VM can reach GitHub raw content, PyPI, Cursor's identity service, and `https://agentcodelab.com`.
- Python 3 and `pip` are available in the Cloud image.
- The repository remains on the same commit throughout synchronization.

Start a fresh Cloud Agent after correcting the cause. Publication is revision-aware, so an already published revision returns `ok` without uploading it again.

## Sync Is `ok` But Symbol Count Is Zero

This can be correct. Arc publishes structural symbols, not arbitrary file content. A repository containing only Markdown, licenses, or other documentation may produce a valid zero-symbol graph.

Verify with a repository containing supported source files before diagnosing a publication failure.

## Repository Is `indexing`, `stale`, Or `error`

- `indexing`: wait for initial processing or publication to finish.
- `stale`: use the last-good snapshot cautiously; it may not match the latest commit.
- `error`: the latest attempt failed. Retry indexing or start a clean Cursor Cloud Agent for that repository.

Do not treat stale or error data as proof of the current implementation.

## OpenCode Does Not Show New Tools

OpenCode loads configuration once. Quit and restart it after editing `~/.config/opencode/opencode.json`.

Then verify both servers:

```bash
opencode mcp list
```

Use `arc` for repositories indexed from your local projects directory and `arc-cloud` for the authenticated shared estate.

## Getting Help

Include the client name, plugin version or pinned commit, repository catalog status, and the output of the relevant MCP status command. Never include OAuth access tokens, refresh tokens, source files, or private manifest contents in a public issue.
