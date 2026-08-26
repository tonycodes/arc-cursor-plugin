---
name: arc-context
description: Build a cross-repository Arc context brief for the current task.
---

# Build Arc context

Use the user's current task as the search query. Run the `arc-estate-context` skill and return a concise brief containing:

1. Likely owning repository
2. Relevant repositories and symbols
3. Runtime dependency relationships
4. Expected blast radius and tests
5. Freshness, ambiguity, or missing-index warnings

Do not modify code as part of this command.
