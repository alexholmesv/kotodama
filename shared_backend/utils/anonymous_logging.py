"""Gunicorn logger that writes no access-log line for responses marked anonymous."""
from gunicorn.glogging import Logger

ANONYMOUS_HEADER = 'X-Anonymous'


class AnonymousAwareLogger(Logger):
    def access(self, resp, req, environ, request_time):
        if any(name.lower() == ANONYMOUS_HEADER.lower() for name, _ in resp.headers):
            return
        super().access(resp, req, environ, request_time)
