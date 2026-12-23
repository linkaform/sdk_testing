# coding: utf-8

"""
Agregar un seguimiento a una incidencia (Agregar seguimiento del detalle;
update_incidence_seguimiento en Sanic) sin tocar la cuenta: se simulan la
incidencia de antes y el guardado, y se revisa qué se manda a guardar.
Notion: TB-393 y TB-394.
"""

import pytest

from .helpers import seguimiento_simulado
from ..data.incidencias_data import (
    CAMPOS_SOLO_LINKAFORM,
    FOLIO_INCIDENCIA,
    GUARDIA_SESION,
    SEGUIMIENTO_EXISTENTE,
    SEGUIMIENTO_NUEVO,
    INCIDENCIA_CON_SEGUIMIENTO,
    ESTATUS_ABIERTO,
    FOLIO_INEXISTENTE,
)

pytestmark = pytest.mark.back("sanic")


@pytest.mark.unit
@pytest.mark.target("update_incidence_seguimiento")
def test_un_seguimiento_nuevo_se_suma_a_los_existentes(accesos_no_api, mocker):
    """
    TB-393: agregar un seguimiento debe guardar los que ya tenía la
    incidencia más el nuevo. El que ya existía conserva a quien lo registró y
    el nuevo lo registra el guardia de la sesión. Si guarda solo el nuevo, se
    pierde el historial de seguimientos.
    """
    acc = accesos_no_api
    guardar = seguimiento_simulado(acc, mocker, [dict(INCIDENCIA_CON_SEGUIMIENTO)])

    acc.update_incidence_seguimiento(FOLIO_INCIDENCIA, dict(SEGUIMIENTO_NUEVO), ESTATUS_ABIERTO)

    f = acc.incidence_fields
    seguimientos = guardar.call_args.args[0]["answers"][f["seguimientos_incidencia"]]
    assert [s[f["accion_correctiva_incidencia"]] for s in seguimientos] == [
        SEGUIMIENTO_EXISTENTE["accion_correctiva_incidencia"],
        SEGUIMIENTO_NUEVO["accion_correctiva_incidencia"],
    ]
    assert [s[f["registrado_por_seguimiento"]] for s in seguimientos] == [
        SEGUIMIENTO_EXISTENTE["registrado_por"],
        GUARDIA_SESION,
    ]


@pytest.mark.unit
@pytest.mark.target("update_incidence_seguimiento")
def test_un_seguimiento_a_un_folio_que_no_existe_da_error_y_no_guarda(accesos_no_api, mocker):
    """
    TB-394: si la incidencia del folio no existe (por ejemplo, la borraron
    mientras el detalle estaba abierto), agregar un seguimiento debe responder
    "No hay una incidencia registrada." sin mandar nada a guardar.
    """
    acc = accesos_no_api
    guardar = seguimiento_simulado(acc, mocker, [])

    with pytest.raises(Exception, match="No hay una incidencia"):
        acc.update_incidence_seguimiento(FOLIO_INEXISTENTE, dict(SEGUIMIENTO_NUEVO), ESTATUS_ABIERTO)

    guardar.assert_not_called()


@pytest.mark.unit
def test_un_seguimiento_conserva_los_campos_que_solo_se_capturan_en_linkaform(accesos_no_api, mocker):
    """El patch reemplaza el registro completo: lo que el back no conoce se vuelve a mandar como estaba."""
    acc = accesos_no_api
    guardar = seguimiento_simulado(acc, mocker, [dict(INCIDENCIA_CON_SEGUIMIENTO)], guardadas=CAMPOS_SOLO_LINKAFORM)

    acc.update_incidence_seguimiento(FOLIO_INCIDENCIA, dict(SEGUIMIENTO_NUEVO), ESTATUS_ABIERTO)

    answers = guardar.call_args.args[0]["answers"]
    assert {k: answers.get(k) for k in CAMPOS_SOLO_LINKAFORM} == CAMPOS_SOLO_LINKAFORM


@pytest.mark.unit
def test_un_seguimiento_no_repone_lo_guardado_en_campos_que_el_back_conoce(accesos_no_api, mocker):
    """El estatus nuevo gana y un tag que la incidencia ya no tiene no vuelve."""
    acc = accesos_no_api
    f = acc.incidence_fields
    guardadas = {f["estatus"]: "cerrado", f["tags"]: [{f["tag"]: "Tag viejo"}]}
    antes = {**INCIDENCIA_CON_SEGUIMIENTO, "tags": []}
    guardar = seguimiento_simulado(acc, mocker, [antes], guardadas=guardadas)

    acc.update_incidence_seguimiento(FOLIO_INCIDENCIA, dict(SEGUIMIENTO_NUEVO), ESTATUS_ABIERTO)

    answers = guardar.call_args.args[0]["answers"]
    assert answers[f["estatus"]] == ESTATUS_ABIERTO.lower()
    assert f["tags"] not in answers


@pytest.mark.unit
def test_un_seguimiento_rechaza_un_folio_que_no_es_texto(accesos_no_api, mocker):
    """Un dict sería un operador de Mongo: podría tocar una incidencia que el usuario no ve."""
    acc = accesos_no_api
    guardar = seguimiento_simulado(acc, mocker, [dict(INCIDENCIA_CON_SEGUIMIENTO)])

    res = acc.update_incidence_seguimiento({"$ne": None}, dict(SEGUIMIENTO_NUEVO), ESTATUS_ABIERTO)

    assert res["status_code"] == 400
    guardar.assert_not_called()


@pytest.mark.unit
def test_un_seguimiento_rechaza_un_folio_vacio(accesos_no_api, mocker):
    """Sin folio no se sabe a qué incidencia va."""
    acc = accesos_no_api
    guardar = seguimiento_simulado(acc, mocker, [dict(INCIDENCIA_CON_SEGUIMIENTO)])

    res = acc.update_incidence_seguimiento("", dict(SEGUIMIENTO_NUEVO), ESTATUS_ABIERTO)

    assert res["status_code"] == 400
    guardar.assert_not_called()
