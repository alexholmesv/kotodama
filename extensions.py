from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_babel import Babel

limiter = Limiter(
    key_func=get_remote_address,
    default_limits=[],
    storage_uri="memory://",
)

# Babel instance — locale_selector and per-vessel translation directory
# are wired in create_app() after the tenant context is available.
babel = Babel()
