"""Dev-only test login gate (vessel_engine/routes/dev_login.py)."""
import pytest

from vessel_engine.routes.dev_login import dev_login_allowed


@pytest.mark.parametrize("flag,host,addr,ok", [
    ('1', 'improvazilla.localhost:5004', '127.0.0.1', True),
    ('1', 'localhost:5004', '::1', True),
    (None, 'improvazilla.localhost:5004', '127.0.0.1', False),   # flag off
    ('0', 'improvazilla.localhost:5004', '127.0.0.1', False),
    ('1', 'improvazilla.example.com', '127.0.0.1', False),       # real host
    ('1', 'evillocalhost', '127.0.0.1', False),                  # suffix trick
    ('1', 'improvazilla.localhost:5004', '10.0.0.5', False),     # not loopback
])
def test_gate(monkeypatch, flag, host, addr, ok):
    if flag is None:
        monkeypatch.delenv('KOTODAMA_DEV_LOGIN', raising=False)
    else:
        monkeypatch.setenv('KOTODAMA_DEV_LOGIN', flag)
    assert dev_login_allowed(host, addr) is ok
