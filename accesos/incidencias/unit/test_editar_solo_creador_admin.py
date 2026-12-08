# coding: utf-8

"""
2612-1773 (GFH): los datos de una incidencia solo los edita quien la creó o
un admin. Quien solo la ve (supervisor de grupo) puede seguir con estatus,
seguimientos, afectaciones y acciones correctivas. update_incidence en Sanic,
sin tocar la cuenta: puede_editar viene en la incidencia de antes.
"""

import pytest

from .helpers import editar_simulado
from ..data.incidencias_data import (
    FOLIO_INCIDENCIA,
    INCIDENCIA_AJENA,
    EDICION_AJENA,
    COMENTARIO_CAMBIADO,
    AFECTACION_CON_MONTO,
    LLAVE_FUERA_DE_LA_LISTA,
)

pytestmark = pytest.mark.back("sanic")


def _ajena(acc, mocker):
    return editar_simulado(acc, mocker, antes=INCIDENCIA_AJENA)


@pytest.mark.bug(1773)
def test_sin_permiso_no_cambia_los_datos(accesos_no_api, mocker):
    """Quien no la creó ni es admin recibe 403 al cambiar un dato y no se guarda nada."""
    acc = accesos_no_api
    mocks = _ajena(acc, mocker)

    res = acc.update_incidence({**EDICION_AJENA, "comentario_incidencia": COMENTARIO_CAMBIADO}, FOLIO_INCIDENCIA)

    assert res.get("status_code") == 403
    assert not mocks["guardar"].called


@pytest.mark.bug(1773)
def test_sin_permiso_si_agrega_afectacion_y_los_datos_quedan_igual(accesos_no_api, mocker):
    """Agregar una afectación desde el detalle sí se guarda, con los datos como estaban."""
    acc = accesos_no_api
    mocks = _ajena(acc, mocker)

    acc.update_incidence({**EDICION_AJENA, "afectacion_patrimonial_incidencia": [dict(AFECTACION_CON_MONTO)]},
                         FOLIO_INCIDENCIA)

    f = acc.incidence_fields
    answers = mocks["guardar"].call_args.args[0]["answers"]
    assert len(answers[f["afectacion_patrimonial_incidencia"]]) == 1
    assert answers[f["comentario_incidencia"]] == INCIDENCIA_AJENA["comentario_incidencia"]


@pytest.mark.bug(1773)
def test_sync_de_la_app_sin_permiso_conserva_los_datos(accesos_no_api, mocker):
    """El sync de la app no se rechaza (perdería el seguimiento): guarda con los datos de antes."""
    acc = accesos_no_api
    mocks = _ajena(acc, mocker)

    res = acc.update_incidence({**EDICION_AJENA, "comentario_incidencia": COMENTARIO_CAMBIADO},
                               FOLIO_INCIDENCIA, conservar_datos=True)

    answers = mocks["guardar"].call_args.args[0]["answers"]
    assert res.get("status_code") == 202
    assert answers[acc.incidence_fields["comentario_incidencia"]] == INCIDENCIA_AJENA["comentario_incidencia"]


@pytest.mark.bug(1773)
def test_sin_permiso_no_acepta_campos_que_la_incidencia_no_trae(accesos_no_api, mocker):
    """Una llave de la forma que la lista no regresa no se escribe para quien no edita."""
    acc = accesos_no_api
    mocks = _ajena(acc, mocker)

    acc.update_incidence({**EDICION_AJENA, LLAVE_FUERA_DE_LA_LISTA: "valor ajeno"}, FOLIO_INCIDENCIA)

    answers = mocks["guardar"].call_args.args[0]["answers"]
    assert acc.incidence_fields[LLAVE_FUERA_DE_LA_LISTA] not in answers
