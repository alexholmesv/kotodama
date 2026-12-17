"""A Familiar's `git init` must never touch the repo a git hook runs in (found 2026-12-17).

The pre-push hook runs the test suite. From a worktree, git hands the hook GIT_DIR = the worktree's git folder;
`git init` in the Familiar folder then set core.bare = true in the main repo and broke every checkout.
"""
import os
import subprocess

from shared_backend.services.familiar_service import _create_familiar_folder


def _git(*args, cwd):
    return subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def test_familiar_git_init_ignores_the_hook_repo(tmp_path, monkeypatch):
    main, worktree = tmp_path / 'main', tmp_path / 'wt'
    main.mkdir()
    _git('init', '-q', cwd=main)
    _git('-c', 'user.name=T', '-c', 'user.email=t@t.local', 'commit', '-q', '--allow-empty', '-m', 'x', cwd=main)
    _git('worktree', 'add', '-q', str(worktree), cwd=main)
    monkeypatch.setenv('GIT_DIR', str(main / '.git' / 'worktrees' / 'wt'))   # what a hook in the worktree sees

    folder = _create_familiar_folder('hook-test', 'Hook', 'Hook Test')

    monkeypatch.delenv('GIT_DIR')
    bare = subprocess.run(['git', 'config', '--file', str(main / '.git' / 'config'), 'core.bare'],
                          capture_output=True, text=True).stdout.strip()
    assert bare == 'false'
    assert os.path.isdir(os.path.join(folder, '.git'))
    assert _git('log', '--oneline', cwd=main) .count('\n') == 0          # still only the one commit
