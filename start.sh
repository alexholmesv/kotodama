#!/usr/bin/env bash
# ============================================================================
# Kotodama Production Startup Script
# Runs on Render before launching gunicorn.
#
# Responsibilities:
#   1. Ensure the persistent-disk data directory exists.
#   2. Initialize the platform database on first boot (if PLATFORM_DB_PATH
#      does not yet exist).
#   3. Hand off to gunicorn via exec (replaces this shell process cleanly).
# ============================================================================
set -euo pipefail

DATA_DIR="${PLATFORM_DB_PATH%/*}"   # Strip filename → get directory component

# --- Ensure persistent disk directories exist --------------------------------
echo "[start.sh] Verifying data directory: ${DATA_DIR}"
mkdir -p "${DATA_DIR}"
mkdir -p "${INSTANCES_DIR}"

# --- First-boot platform DB initialization -----------------------------------
if [ ! -f "${PLATFORM_DB_PATH}" ]; then
    echo "[start.sh] Platform DB not found. Running db_init.py ..."
    python db_init.py
    echo "[start.sh] Platform DB initialized at ${PLATFORM_DB_PATH}"
else
    echo "[start.sh] Platform DB already exists. Skipping init."
fi

# --- Launch gunicorn ---------------------------------------------------------
echo "[start.sh] Starting gunicorn..."
exec gunicorn -c gunicorn.conf.py app:app
