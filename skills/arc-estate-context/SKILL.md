---
name: arc-estate-context
description: Discover ownership, symbols, dependencies, and likely blast radius across an organization's repositories. Use when a task spans repos, changes a shared contract, or the relevant implementation is unknown.
---

# Arc Estate Context

Build a compact, evidence-based context map before editing.

1. Call `get_estate_context` with the user's task or the central symbol/package name.
2. Group relevant results by repository and note each result's freshness.
3. Call `traverse_code_estate` from the likely owning repository when package relationships matter.
4. If Arc reports ambiguous providers, present them explicitly and narrow the search instead of guessing.
5. Use the repository-specific graph tools to inspect callers, importers, tests, and affected flows in the repositories selected above.
6. Report the likely owner, affected repositories, key symbols, and remaining uncertainty.
7. Only then make or recommend code changes.

Prefer exact symbol or package searches over broad prose. Do not claim current coverage for repositories whose catalog state is stale or error.
