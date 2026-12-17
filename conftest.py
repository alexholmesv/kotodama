"""Root pytest setup, loaded before every test folder (tests/ and vessel_engine/**/tests/).

Git hook safety (2026-12-17): the pre-push hook runs the test suite with git's own variables set (GIT_DIR and
friends point at the repo being pushed; from a worktree, the main repo's worktree folder). Any test that runs
`git` would then act on that real repo: `git init` there set core.bare = true in ~/Developer/kotodama and broke
every checkout, twice. Clearing these variables here, before any test or app import, keeps every test on its
own temp folders no matter where the suite is started from.
"""
import os

_GIT_REPO_VARS = (
    "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_QUARANTINE_PATH", "GIT_PREFIX", "GIT_NAMESPACE",
)

for _name in _GIT_REPO_VARS:
    os.environ.pop(_name, None)
