---
name: Git history rewrites
description: Safety rules learned while cleaning repository commit identity and metadata.
---

Create and verify a complete bundle before rewriting history. Confirm the final tree matches the old tip, then update each remote only when its current tip is exactly known.

**Why:** Shared backup refs can disappear or change during a rewrite, making an earlier force-with-lease expectation stale. Git filter commit callbacks also receive parents as `-p <hash>` pairs, not bare hashes. The internal backup server may enforce append-only history and reject every rewrite.

**How to apply:** Use exact force-with-lease checks for existing refs, recreate a ref normally only when the remote confirms it is absent, parse the first parent from the `-p <hash>` argument pair when filtering empty commits, and treat an append-only rejection as a hard boundary.