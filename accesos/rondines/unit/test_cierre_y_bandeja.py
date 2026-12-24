# coding: utf-8

"""Cierre automático de rondines por Sanic y la bandeja (CouchDB) del guardia.
Back: close_rondines en accesos_service.py (sdk-modules-sanic)."""

import pytest

from ..data.rondines_data import USER_ID_GUARDIA, RONDIN_ID, HERMANO_ID, PADRE_ID, PATCH_OK, PATCH_ERROR

pytestmark = pytest.mark.back("sanic")

OTRO_GUARDIA = 9911
VENCIDO = "2026-01-01 08:00:00"
FUTURO = "2099-01-01 08:00:00"


def rondin(id_, guardia, fecha=VENCIDO):
    return {"_id": id_, "rondinero_id": [guardia], "estatus_del_recorrido": "programado", "fecha_programacion": fecha}


@pytest.fixture
def cierre(accesos_no_api, mocker):
    """Bandejas simuladas: `find` regresa los ids pedidos; se guarda qué se borró de cada una."""
    acc = accesos_no_api
    acc.user = {"user_id": USER_ID_GUARDIA}
    borrados, consultas = {}, []

    def bandeja(nombre):
        db = mocker.MagicMock()

        def buscar(consulta):
            consultas.append(consulta["selector"])
            return [{"_id": i, "_rev": "1"} for i in consulta["selector"].get("_id", {}).get("$in", ["en-curso"])]

        db.find.side_effect = buscar
        db.update.side_effect = lambda docs: borrados.setdefault(nombre, []).extend(d["_id"] for d in docs)
        return db

    couch = mocker.MagicMock()
    couch.set_db.side_effect = bandeja
    mocker.patch.object(acc.lkf_api, "couch", couch, create=True)
    mocker.patch.object(acc, "get_couch_user_db", side_effect=bandeja)
    mocker.patch.object(acc.lkf_api, "get_user_by_id", return_value={"timezone": "America/Mexico_City"})
    guardar = mocker.patch.object(acc.lkf_api, "patch_multi_record", return_value=dict(PATCH_OK))
    return {"acc": acc, "borrados": borrados, "consultas": consultas, "couch": couch, "guardar": guardar}


@pytest.mark.unit
@pytest.mark.target("close_rondines")
def test_cada_rondin_cerrado_sale_solo_de_la_bandeja_de_su_guardia(cierre):
    """
    Si falla, se borran rondines en curso ("received") o se limpia la bandeja
    del último guardia de la lista en vez de la de cada quien.
    """
    cierre["acc"].close_rondines([
        rondin(RONDIN_ID, USER_ID_GUARDIA),
        rondin(HERMANO_ID, OTRO_GUARDIA),
        rondin(PADRE_ID, OTRO_GUARDIA, FUTURO),
    ])
    assert cierre["borrados"] == {f"clave_{USER_ID_GUARDIA}": [RONDIN_ID], f"clave_{OTRO_GUARDIA}": [HERMANO_ID]}
    assert cierre["guardar"].call_args.kwargs["record_id"] == [RONDIN_ID, HERMANO_ID]


@pytest.mark.unit
@pytest.mark.target("close_rondines")
def test_sin_vencidos_no_toca_registros_ni_bandejas(cierre):
    """Si falla, cada corrida manda un PATCH vacío y revisa bandejas sin motivo."""
    cierre["acc"].close_rondines([rondin(RONDIN_ID, USER_ID_GUARDIA, FUTURO)])
    assert (cierre["guardar"].called, cierre["consultas"]) == (False, [])


@pytest.mark.unit
@pytest.mark.target("close_rondines")
def test_si_linkaform_no_cierra_el_rondin_sigue_en_la_bandeja(cierre):
    """Si falla, el guardia pierde de su bandeja un rondín que sigue abierto."""
    cierre["guardar"].return_value = dict(PATCH_ERROR)
    cierre["acc"].close_rondines([rondin(RONDIN_ID, USER_ID_GUARDIA)])
    assert cierre["borrados"] == {}


@pytest.mark.unit
@pytest.mark.target("close_rondines")
def test_si_couchdb_no_responde_el_rondin_se_cierra_igual(cierre):
    """Si falla, un problema de CouchDB vuelve a dejar los rondines abiertos."""
    cierre["couch"].set_db.side_effect = RuntimeError("sin CouchDB")
    cierre["acc"].get_couch_user_db.side_effect = RuntimeError("sin CouchDB")
    assert cierre["acc"].close_rondines([rondin(RONDIN_ID, USER_ID_GUARDIA)]) == PATCH_OK
