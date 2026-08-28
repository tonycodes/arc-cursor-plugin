# Security

The plugin contains no credentials. Hosted Arc access uses `https://agentcodelab.com/mcp` with MCP OAuth discovery and PKCE. Cursor Cloud publication also fetches an integrity-pinned bridge from GitHub and pinned graph tooling from PyPI when it is not already available in the Cloud image.

Cursor Cloud workspace publication uses short-lived Cursor workload identity tokens. Before publication, the bridge requires a clean Git worktree and verifies that the checkout origin matches the repository claims in that identity.

The published estate snapshot contains the canonical repository host/path, commit revision, structural symbol metadata (`qualified_name`, `name`, `kind`, repository-relative file path, and language), and size-limited dependency manifests. Application source contents, prompts, absolute local paths, branch names, remote credentials, and OAuth tokens are not uploaded.

Cursor Cloud does not mount marketplace plugin files into agent VMs. The launcher downloads the bridge from an immutable public Git commit, verifies a pinned SHA-256 digest, and executes it in memory. Graph tooling is pinned to a specific package version and installed into temporary storage when the Cloud image does not provide `uvx`.

OAuth credentials are managed by the client. OpenCode stores MCP credentials in `~/.local/share/opencode/mcp-auth.json`; Cursor manages its own credential storage. Never commit those files or copy their contents into issues.

Report security issues privately to `me@tony.codes` rather than opening a public issue.
