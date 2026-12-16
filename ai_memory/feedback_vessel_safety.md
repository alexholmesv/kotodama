---
name: feedback_vessel_safety
description: "Hard rules about vessel directories, db data, and destructive operations — established after Claude destroyed bigyes.db"
metadata: 
  node_type: memory
  type: feedback
  originSessionId: e2cc80ab-30a6-4290-901d-e51a857a507e
---

**NEVER `rm -rf` a vessel directory** (`instances/<vessel>`). Never run any command that removes working-tree vessel content.

**NEVER re-provision or re-init a vessel** in a way that touches or replaces the database. Submodule pointer problems are solved with pointer-only surgery in `.git/modules/` and `.gitmodules` only — never by removing the working tree.

**NEVER push to git until verified locally** — routes.py working, Flask server started, bigyes (the production vessel) responding normally.

**Why:** Claude recommended `git submodule deinit -f instances/bigyes && git rm --cached instances/bigyes && rm -rf instances/bigyes` to fix a Render build error. This destroyed bigyes.db. Production lost several hours of client-added user data; only a 2am Render snapshot was recoverable. User was rightfully furious.

**How to apply:** Any time a submodule, git, or filesystem issue involves a vessel directory: propose pointer-only fixes only. Present the commands, get confirmation, never execute destructively. If in doubt, stop and ask. Also applies to Render deploy troubleshooting — never suggest touching the working tree of a vessel to fix a remote build issue.

**Linked**: [[project_kotodama_current_state]]
