#!/usr/bin/env bash
# ============================================================================
# Kotodama Production Startup Script
# Runs on Render before launching gunicorn.
#
# Responsibilities:
#   1. Ensure the persistent-disk data directory exists.
#   2. Initialize the platform database on first boot (if PLATFORM_DB_PATH
#      does not yet exist).
#   3. Sync Vessel submodule files, and any Familiar with a git_remote_url, onto
#      the persistent disk.
#   4. Hand off to gunicorn via exec (replaces this shell process cleanly).
# ============================================================================
set -euo pipefail

DATA_DIR="${PLATFORM_DB_PATH%/*}"   # Strip filename → get directory component

# --- Ensure persistent disk directories exist --------------------------------
echo "[start.sh] Verifying data directory: ${DATA_DIR}"
mkdir -p "${DATA_DIR}"
mkdir -p "${INSTANCES_DIR}"
mkdir -p "${FAMILIARS_DIR:-familiars}"
mkdir -p "${FAMILIAR_AVATAR_DIR:-static/familiar_avatars}"

# --- First-boot platform DB initialization -----------------------------------
if [ ! -f "${PLATFORM_DB_PATH}" ]; then
    echo "[start.sh] Platform DB not found. Running db_init.py ..."
    python db_init.py
    echo "[start.sh] Platform DB initialized at ${PLATFORM_DB_PATH}"
else
    echo "[start.sh] Platform DB already exists. Skipping init."
fi

# --- Pre-deploy snapshot of every live database -------------------------------
# Taken BEFORE any file on the persistent disk is touched, so a bad deploy can always be
# rolled back to the data as it was. A failed snapshot is loud but never blocks boot.
echo "[start.sh] Snapshotting databases before sync..."
python scripts/backup_databases.py \
    || echo "[start.sh] WARNING: pre-deploy database snapshot reported failures — continuing boot."

# --- Sync vessel templates/static from git submodules → persistent disk ------
# On every deploy, copy template and static files from the cloned submodule
# directories (build layer) into /var/data/instances/<slug>/.
# DB files are explicitly excluded — the live database is never overwritten. That includes SQLite's
# -wal / -shm / -journal sidecars: the live WAL holds committed writes not yet merged into the .db,
# so overwriting it with a stale copy from git silently loses recent data (members, sign-ups).
if [ -d "instances" ]; then
    echo "[start.sh] Syncing vessel files to persistent disk..."
    for vessel_dir in instances/*/; do
        [ -d "$vessel_dir" ] || continue
        slug=$(basename "$vessel_dir")
        dest="${INSTANCES_DIR}/${slug}"
        mkdir -p "$dest"
        rsync -a --exclude="*.db" --exclude="*.db-*" --exclude="*.sqlite*" --exclude=".git" "${vessel_dir}" "${dest}/"
        echo "[start.sh] Synced vessel: ${slug}"
    done
else
    echo "[start.sh] No instances/ directory found — skipping vessel sync."
fi

# --- Sync Familiars from their own external git repos → persistent disk ------
# Unlike Vessels, Familiars are NOT Kotodama submodules (FAMILIARS.md §2) — there is no
# local build-layer copy to rsync from. Each Familiar with a git_remote_url set is
# fetched fresh over the network instead. Re-assert the GITHUB_TOKEN credential rewrite
# here (not just in buildCommand) so this works even if Render ever isolates the start
# phase's git config from the build phase's.
if [ -n "${GITHUB_TOKEN:-}" ]; then
    git config --global url."https://${GITHUB_TOKEN}@github.com/".insteadOf "https://github.com/"
fi
echo "[start.sh] Syncing Familiars with a git_remote_url..."
python -c "from shared_backend.services.familiar_sync_service import sync_all_familiars_from_git; sync_all_familiars_from_git()" \
    || echo "[start.sh] WARNING: Familiar git sync raised unexpectedly — continuing boot anyway."

# --- Launch gunicorn ---------------------------------------------------------
echo "[start.sh] Starting gunicorn..."
exec gunicorn -c gunicorn.conf.py app:app
