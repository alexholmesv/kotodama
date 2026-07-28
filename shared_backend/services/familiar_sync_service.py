"""Sync a Familiar's files from its own external git repo (FAMILIARS.md §2).

Familiars are plain, unlinked git repos — Kotodama's own repo deliberately never tracks
their contents (familiars/*/ is gitignored, no submodule relationship). That's correct
for local dev, but it means there was previously no path at all for a Familiar's actual
files to reach production: a Familiar created locally (folder + registry row) only ever
existed on the machine that created it. This module is that missing path, for Familiars
that opt in by having a git_remote_url set (db_init.py's migrate_familiars_git_remote_url).

Split out from familiar_service.py (creation + registry lookup) and familiar_edit_service.py
(uploads/renames) to keep all three files under AI_LAWS Law 2's 400-line limit — "sync from
an external remote" is a distinct enough concern to warrant its own file.
"""
import os
import subprocess

from shared_backend.services.familiar_service import get_all_familiars, get_familiar_by_slug

# Generous but bounded — a hung clone/fetch must not hang the whole boot sequence
# (start.sh calls sync_all_familiars_from_git() during production startup).
GIT_SYNC_TIMEOUT_SECONDS = 120

# Fallback branch names tried, in order, only if the local clone has no
# refs/remotes/origin/HEAD symbolic ref to read the real default branch from
# (see _resolve_default_branch below).
FALLBACK_BRANCH_NAMES = ('main', 'master')


def _run_git(args: list[str], cwd: str = None) -> subprocess.CompletedProcess:
    """Run a git command with the standard timeout/capture settings used throughout
    this module. Raises subprocess.CalledProcessError/TimeoutExpired on failure — callers
    decide whether to propagate or swallow (sync_all_familiars_from_git swallows per
    Familiar; sync_familiar_from_git itself does not, so a single on-demand admin
    "Sync from Git" call surfaces its real error).

    Args:
        args: git subcommand and arguments, e.g. ['clone', url, path] (without the
            leading 'git' or a '-C' — pass cwd separately instead)
        cwd: working directory for the command, or None to run outside any repo
            (e.g. the initial clone, which doesn't have a repo yet)

    Returns:
        The completed subprocess.CompletedProcess
    """
    return subprocess.run(
        ['git'] + args,
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
        timeout=GIT_SYNC_TIMEOUT_SECONDS,
    )


def _resolve_default_branch(folder_path: str) -> str:
    """Determine the remote's default branch for an already-cloned Familiar folder.

    A plain `git clone` always sets up refs/remotes/origin/HEAD as a symbolic ref pointing
    at the remote's actual default branch — reading it back is the accurate way to find
    that branch name again later, rather than assuming 'main'. Falls back to trying each
    name in FALLBACK_BRANCH_NAMES only if that ref is somehow missing (e.g. a folder that
    was cloned by some other means).

    Args:
        folder_path: path to the Familiar's already-cloned folder

    Returns:
        Branch name, e.g. "main"
    """
    try:
        result = _run_git(['symbolic-ref', 'refs/remotes/origin/HEAD'], cwd=folder_path)
        return result.stdout.strip().rsplit('/', 1)[-1]
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        for candidate in FALLBACK_BRANCH_NAMES:
            try:
                _run_git(['rev-parse', '--verify', f'origin/{candidate}'], cwd=folder_path)
                return candidate
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
                continue
        raise RuntimeError(
            f"Could not determine the default branch for '{folder_path}' "
            f"(no origin/HEAD, no {'/'.join(FALLBACK_BRANCH_NAMES)})."
        )


def sync_familiar_from_git(slug: str) -> dict:
    """Clone (first time) or hard-reset (subsequent syncs) a Familiar's folder to match
    its git_remote_url exactly.

    A hard reset + clean is deliberate: the production folder is meant to be an exact
    mirror of the remote, not a working copy with local edits — any local drift (e.g. from
    the admin Upload button) would otherwise silently survive a sync and diverge from what
    the Familiar's own repo says it should be.

    Args:
        slug: Familiar slug

    Returns:
        dict: {'slug', 'git_remote_url', 'commit'} — commit is the resulting HEAD sha

    Raises:
        ValueError: unknown slug, or the Familiar has no git_remote_url set
        RuntimeError: the underlying git command failed or timed out
    """
    familiar = get_familiar_by_slug(slug)
    if not familiar:
        raise ValueError(f"No Familiar found for slug '{slug}'.")

    git_remote_url = familiar.get('git_remote_url')
    if not git_remote_url:
        raise ValueError(f"Familiar '{slug}' has no git_remote_url set — nothing to sync from.")

    folder_path = familiar['folder_path']

    try:
        if os.path.isdir(os.path.join(folder_path, '.git')):
            branch = _resolve_default_branch(folder_path)
            _run_git(['fetch', '--quiet', 'origin'], cwd=folder_path)
            _run_git(['checkout', '--quiet', branch], cwd=folder_path)
            _run_git(['reset', '--hard', f'origin/{branch}'], cwd=folder_path)
            _run_git(['clean', '-fd'], cwd=folder_path)
        else:
            # Clone creates folder_path itself — must not already exist as a non-empty dir.
            if os.path.isdir(folder_path) and os.listdir(folder_path):
                raise RuntimeError(
                    f"'{folder_path}' exists and is non-empty but has no .git — "
                    "refusing to clone over it. Remove it manually first if this is intentional."
                )
            _run_git(['clone', '--quiet', git_remote_url, folder_path])

        commit = _run_git(['rev-parse', 'HEAD'], cwd=folder_path).stdout.strip()
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"git sync for '{slug}' timed out after {GIT_SYNC_TIMEOUT_SECONDS}s.") from exc
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"git sync for '{slug}' failed: {exc.stderr.strip()}") from exc

    return {'slug': slug, 'git_remote_url': git_remote_url, 'commit': commit}


def sync_all_familiars_from_git() -> list[dict]:
    """Sync every Familiar that has a git_remote_url set. Called from start.sh on every
    production boot, mirroring the existing Vessel-submodule sync loop there — except
    Familiars are fetched fresh over the network each time (no local build-layer copy
    exists for them, since they're not submodules of Kotodama's own repo).

    Never raises: one Familiar's sync failure (network hiccup, bad remote, timeout) must
    not block every other Familiar or the app's own startup — matches the resilience
    pattern already used by refresh_familiar_health() and _write_familiar_readme() in
    familiar_service.py. Failures are logged and reported in the returned list instead.

    Returns:
        list of per-Familiar result dicts: {'slug', 'ok': bool, 'detail': str}
    """
    results = []
    for familiar in get_all_familiars():
        slug = familiar['slug']
        if not familiar.get('git_remote_url'):
            continue
        try:
            outcome = sync_familiar_from_git(slug)
            print(f"[familiar_sync] '{slug}' synced OK at {outcome['commit'][:12]}")
            results.append({'slug': slug, 'ok': True, 'detail': outcome['commit']})
        except (ValueError, RuntimeError) as exc:
            print(f"[familiar_sync] WARNING: '{slug}' sync failed: {exc}")
            results.append({'slug': slug, 'ok': False, 'detail': str(exc)})
    return results
