"""
Kotodama — Gunicorn Production Configuration
=============================================
SQLite + WAL mode is safe with multiple sync workers (reads are concurrent;
writes serialize at the DB layer). We cap at 2 workers to stay well within
SQLite's write-concurrency comfort zone on a single-disk instance.

Render injects $PORT; gunicorn binds to it automatically via this config.
"""
import os
import multiprocessing

# ---------------------------------------------------------------------------
# Network
# ---------------------------------------------------------------------------
# Render sets $PORT (default 10000). Bind to it so health checks pass.
bind = f"0.0.0.0:{os.environ.get('PORT', '10000')}"

# ---------------------------------------------------------------------------
# Workers
# ---------------------------------------------------------------------------
# 2 sync workers: enough headroom for concurrent requests without hammering
# SQLite with write contention. Revisit if you migrate to Postgres.
workers = 2
worker_class = "sync"

# ---------------------------------------------------------------------------
# Timeouts
# ---------------------------------------------------------------------------
timeout = 120       # seconds before a worker is killed (long enough for slow queries)
keepalive = 5       # seconds to keep idle connections alive

# ---------------------------------------------------------------------------
# Logging — write to stdout/stderr so Render captures them in the log stream
# ---------------------------------------------------------------------------
logger_class = "shared_backend.utils.anonymous_logging.AnonymousAwareLogger"
accesslog = "-"
errorlog  = "-"
loglevel  = "info"
access_log_format = '%(h)s %(l)s %(u)s %(t)s "%(r)s" %(s)s %(b)s "%(f)s" "%(a)s" %(D)sµs'
