# coding: utf-8

"""Contratistas: documentos decididos por mes, con y sin IA.

Back: contratistas_documentos.py (get_contadores_ia, _doc_decidio). Se corren a
mano (no están en test_unit_cases.py).
"""

from datetime import date

import pytest

pytestmark = pytest.mark.back("sanic")

CLIENTE = "cliente"


@pytest.fixture
def cliente(accesos_no_api, mocker):
    acc = accesos_no_api
    acc.DOCUMENTOS_FORM = 1
    mocker.patch.object(acc, "_req_solo_mi_cuenta")
    mocker.patch.object(acc, "ctr_empresa_propia", return_value={"_id": CLIENTE})
    mocker.patch.object(acc, "_ctr_hoy", return_value=date(2027, 1, 5))
    return acc


def contar(acc, mocker, versiones, decision="pendiente", revisor="", fecha=""):
    """{mes: (con IA, sin IA)} de un documento, solo los meses con algo."""
    f = acc.ctr_f["documentos_de_cumplimiento"]
    a = {f["versiones"]: [{f["version_decidio"]: q, f["version_decidio_fecha"]: d} if q else {} for q, d in versiones],
         f["aprobaciones"]: [{f["aprobacion_cliente_id"]: CLIENTE, f["aprobacion_decision"]: decision,
                              f["aprobacion_revisor"]: revisor, f["aprobacion_fecha"]: fecha}]}
    mocker.patch.object(acc, "_ctr_find", return_value=[{"_id": "d", "answers": a}])
    return {m["mes"]: (m["con_ia"], m["sin_ia"]) for m in acc.get_contadores_ia()["meses"] if m["total"]}


@pytest.mark.unit
@pytest.mark.target("get_contadores_ia")
def test_cada_version_cuenta_en_el_mes_en_que_se_decidio(cliente, mocker):
    """Subir otra versión no borra lo que ya se había contado."""
    versiones = [("IA", "2026-12-30 10:00:00"), ("Persona", "2027-01-02 09:00:00"), (None, None)]
    assert contar(cliente, mocker, versiones) == {"2026-12": (1, 0), "2027-01": (0, 1)}


@pytest.mark.unit
@pytest.mark.target("get_contadores_ia")
def test_lo_decidido_antes_de_la_marca_sale_de_la_aprobacion(cliente, mocker):
    """Sin esto diciembre saldría en cero."""
    assert contar(cliente, mocker, [(None, None)], "aprobado", "IA (91 %)", "2026-12-22 10:00:00") == {"2026-12": (1, 0)}
    assert contar(cliente, mocker, [(None, None)], "rechazado", "Ana", "2026-12-22 10:00:00") == {"2026-12": (0, 1)}
    # La IA dudó: nadie lo ha decidido.
    assert contar(cliente, mocker, [(None, None)], "pendiente", "IA (60 %)", "2026-12-22 10:00:00") == {}
    # Constancia de una sesión: nace aceptada sin que nadie la revise.
    assert contar(cliente, mocker, [(None, None)], "aprobado", "Sesión", "2026-12-22 10:00:00") == {}


@pytest.mark.unit
@pytest.mark.target("_doc_decidio")
def test_corregir_a_la_ia_no_cambia_quien_decidio_primero(cliente):
    """Lo que ya leyó y decidió la IA se cuenta como suyo."""
    f = cliente.ctr_f["documentos_de_cumplimiento"]
    v = cliente._doc_decidio(cliente._doc_decidio({}, "IA"), "Persona")
    assert v[f["version_decidio"]] == "IA"
