# coding: utf-8

"""Ambiente con el que arranca Sanic. Back: app/config/settings.py."""

import pytest

pytestmark = pytest.mark.back("sanic")

C10_TRIGGERS = ["_couch_de_la_cuenta"]


@pytest.fixture
def ajustes(monkeypatch):
    from config import settings as ajustes

    monkeypatch.setattr(ajustes, "_USE_LOCAL_SETTINGS", False)
    return ajustes


@pytest.mark.unit
@pytest.mark.target("_couch_de_la_cuenta")
def test_una_cuenta_de_produccion_usa_el_couchdb_de_produccion(ajustes):
    """
    La imagen no trae secrets/current_env y arranca como preprod. Si falla, los
    avisos en bandeja y los rondines van al CouchDB de desarrollo (Unauthorized).
    """
    config = {"HOST": "app.linkaform.com", "COUCH_ENV": "dev"}
    ajustes._couch_de_la_cuenta(config)
    assert config["COUCH_ENV"] == "prod"


@pytest.mark.unit
@pytest.mark.target("_couch_de_la_cuenta")
def test_preprod_no_termina_en_el_couchdb_de_produccion(ajustes):
    """La misma imagen corre en preprod: si falla, preprod escribe en datos reales."""
    config = {"HOST": "preprod.linkaform.com", "COUCH_ENV": "dev"}
    ajustes._couch_de_la_cuenta(config)
    assert config["COUCH_ENV"] == "dev"


@pytest.mark.unit
@pytest.mark.target("_couch_de_la_cuenta")
def test_en_desarrollo_manda_lo_que_eligio_workon(ajustes, monkeypatch):
    """./lkf workon decide el ambiente en la máquina del equipo."""
    monkeypatch.setattr(ajustes, "_USE_LOCAL_SETTINGS", True)
    config = {"HOST": "app.linkaform.com", "COUCH_ENV": "dev"}
    ajustes._couch_de_la_cuenta(config)
    assert config["COUCH_ENV"] == "dev"
