# Arc for Cursor

Arc gives Cursor agents structural code intelligence for the current repository and authenticated context across an organization's entire code estate.

## Included

- Hosted Arc MCP connection using OAuth discovery
- Automatic code-estate synchronization from clean Cursor-managed Cloud Agent workspaces
- Always-on guidance for cross-repository impact checks
- `arc-estate-context` skill for ownership and dependency research
- Read-only `estate-explorer` agent
- `/arc-context` command for a compact context brief

## Install from the private marketplace

Add the Origin repository as a user marketplace:

```bash
cursor-agent plugin marketplace add https://github.com/tonycodes/arc-cursor-plugin
```

Open **Customize**, install **Arc Code Intelligence** from `arc-marketplace`, enable it, and complete the OAuth login.

## Install locally

Symlink this repository into Cursor's local plugin directory, then reload Cursor:

```bash
mkdir -p ~/.cursor/plugins/local
ln -s "$PWD" ~/.cursor/plugins/local/arc-code-intelligence
```

Open **Customize**, enable Arc, and complete the OAuth login. No API key is stored in this repository or in the plugin configuration.

The hosted server is registered as `arc-cloud` so it can coexist with a local `arc` graph server.

## Cloud Agents

The MCP server uses the authenticated Arc account or organization as its scope. A cloud agent can work in one checked-out repository while using Arc to find symbols, dependency relationships, and impact in other indexed repositories. It does not need to clone the full estate.

The `arc-workspace` stdio server automatically builds and publishes a repository symbol snapshot when the plugin runs on a Cursor-managed Cloud Agent VM. Publication is estate-only: it powers authenticated cross-repository estate search and does not create or replace a hosted full graph shard. The bridge remains disabled on local Cursor sessions, refuses dirty worktrees or origins outside the Cloud Agent's OIDC repository claims, and sends only graph symbols plus size-capped dependency manifests. No repository source files are uploaded.

Cursor Cloud does not mount marketplace plugin files into agent VMs. The MCP launcher therefore downloads the bridge from an immutable public commit, verifies its pinned SHA-256 digest, and executes it in memory.

## Validate

```bash
python3 scripts/validate.py
```

## Marketplace status

The repository is also a private `arc-marketplace` for controlled validation. Public Cursor Marketplace publication still requires manual review and a public source repository.
