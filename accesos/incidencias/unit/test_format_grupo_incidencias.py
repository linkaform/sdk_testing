# coding: utf-8

"""
Armar las incidencias que se registran desde el check de un rondín
(format_grupo_incidencias en Sanic) sin tocar la cuenta.
Notion: TB-349.
"""

import pytest

from ..data.incidencias_data import (
    GUARDIA_SESION,
    INCIDENCIA_DE_RONDIN,
    COMENTARIO_DE_RONDIN,
    FOLIO_CHECK_RONDIN,
)

pytestmark = pytest.mark.back("sanic")


@pytest.mark.bug(1603)
def test_incidencia_de_rondin_se_arma_con_su_estatus(accesos_no_api, mocker):
    """
    TB-349: la incidencia capturada en el check de un rondín se arma para la
    bitácora de incidencias y nace abierta, con su comentario y una gravedad
    válida. Antes tronaba con KeyError 'comentario_incidente_bitacora'.
    Ticket 2611-1603.
    """
    acc = accesos_no_api
    mocker.patch.object(acc, "get_employee_name", return_value=GUARDIA_SESION)

    incidencias = acc.format_grupo_incidencias(
        [{acc.f["incidente_open"]: INCIDENCIA_DE_RONDIN, acc.f["comentario_incidente_bitacora"]: COMENTARIO_DE_RONDIN}], {}, FOLIO_CHECK_RONDIN
    )

    f = acc.incidence_fields
    assert incidencias[0][f["tipo_incidencia"]] == INCIDENCIA_DE_RONDIN
    assert incidencias[0][f["estatus"]] == "abierto"
    assert incidencias[0][f["comentario_incidencia"]] == COMENTARIO_DE_RONDIN
    assert incidencias[0][f["prioridad_incidencia"]] == "leve"
