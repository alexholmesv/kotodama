"""Owner invite links must use the public vessel host, never a dev suffix like .localhost."""
from kotodama_admin.routes import _vessel_public_origin


def test_dev_suffix_is_dropped_and_base_domain_used(monkeypatch):
    monkeypatch.setenv("BASE_DOMAIN", "kotodamaapp.com")
    assert _vessel_public_origin({"subdomain": "improvazilla.localhost"}) == "https://improvazilla.kotodamaapp.com"
    assert _vessel_public_origin({"subdomain": "bigyes"}) == "https://bigyes.kotodamaapp.com"


def test_falls_back_to_slug(monkeypatch):
    monkeypatch.setenv("BASE_DOMAIN", "kotodamaapp.com")
    assert _vessel_public_origin({"vessel_slug": "dojodesk"}) == "https://dojodesk.kotodamaapp.com"


def test_without_base_domain_the_stored_host_is_kept(monkeypatch):
    monkeypatch.delenv("BASE_DOMAIN", raising=False)
    assert _vessel_public_origin({"subdomain": "testschool.localhost"}) == "https://testschool.localhost"

