Read architechure.md in the root, changelog for the base app. In the instances subfolder, read all the architecture documents for each vessel, as well as their changelogs.

**MANDATORY — Read `GIT_WORKFLOW.md` before every session.** It defines the commit/push/verify protocol that all AIs must follow exactly. The short version is below; the full rules (parallel AI coordination, production verification, manual deploy steps) are in that file.

## Session Start — Always Run First

```bash
bash scripts/git-clean.sh   # clear stale lock files before anything else
git fetch origin
git status                  # must be clean before touching anything
git log --oneline -5
```

## Repo Structure

Kotodama is the **parent repo** (`github.com/alexholmesv/kotodama`). Each vessel instance is a **git submodule** living under `instances/`:

| Vessel     | Submodule path        | Remote                                    |
|------------|-----------------------|-------------------------------------------|
| bigyes     | instances/bigyes      | github.com/alexholmesv/vessel-bigyes      |
| dojodesk   | instances/dojodesk    | github.com/alexholmesv/vessel-dojodesk    |
| rayfitness | instances/rayfitness  | github.com/alexholmesv/vessel-rayfitness  |

The parent repo stores a **SHA pointer** to each submodule's current commit. If that SHA doesn't exist in the submodule's remote yet, any clone or deploy of the parent will fail.

## Push Order — Non-Negotiable

**Always push the vessel (submodule) before pushing the parent.**

```
# 1. Commit and push inside the vessel first
cd instances/<vessel>
git add -A
git commit -m "..."
git push origin main          # vessel SHA must exist on remote BEFORE step 2

# 2. Then update and push the parent pointer
cd ../..                      # back to kotodama root
git add instances/<vessel>
git commit -m "vessel(<vessel>): advance submodule pointer"
git push origin main
```

If multiple vessels changed in the same session, push **all vessels first**, then commit all pointer updates in the parent in a single pass.

## Why This Order Matters

The parent commit records a fixed SHA. If the parent is pushed first, production (Render) will try to checkout a submodule SHA that doesn't exist on the vessel's remote yet — the deploy breaks with a submodule resolution error. Vessel push first eliminates this entirely.

## Handling Older Commits

When a vessel has multiple unpushed commits, push them as-is (`git push origin main`). Never rebase or amend commits that already exist locally just to linearize — push the full history in chronological order. Rewriting history on a shared branch causes divergence between local, the submodule remote, and the parent's stored pointer.

If commits are already out of order (vessel remote is ahead of local pointer), run:
```
cd instances/<vessel> && git pull --rebase origin main
```
then re-push the vessel before updating the parent pointer.