# coding: utf-8

"""
Agregar un seguimiento a una incidencia (update_incidence_seguimiento en
Sanic) sin tocar la cuenta: se simulan la incidencia de antes y el guardado,
y se revisa qué se manda a guardar.
Notion: TB-347 y TB-395.
"""

import pytest

from .helpers import incidencia_con_falla, seguimiento_simulado
from ..data.incidencias_data import (
    FOLIO_INCIDENCIA,
    GUARDIA_SESION,
    EDITADO_OK,
    SEGUIMIENTO_NUEVO,
    INCIDENCIA_CON_SEGUIMIENTO,
    ESTATUS_ABIERTO,
    SEGUIMIENTO_VACIO,
)

pytestmark = pytest.mark.back("sanic")


@pytest.mark.bug(1602)
def test_agregar_seguimiento_conserva_la_liga_a_la_falla_y_los_datos_del_robo(accesos_no_api, mocker):
    """
    TB-347: el seguimiento rearma toda la incidencia para guardarla; si deja
    fuera la liga a la falla y los datos del robo (placas, marca), se borran de
    la incidencia al agregar un seguimiento.
    Ticket 2611-1602.
    """
    acc = accesos_no_api
    antes = incidencia_con_falla(acc)
    mocker.patch.object(acc, "get_list_incidences", return_value=[antes])
    mocker.patch.object(acc, "_reporta_sesion", return_value=GUARDIA_SESION)
    mocker.patch.object(acc.lkf_api, "get_metadata", return_value={})
    mocker.patch.object(acc, "get_record_by_folio", return_value={"_id": antes["_id"]})
    mocker.patch.object(acc, "registrar_cambios_incidencia")
    guardar = mocker.patch.object(acc.net, "patch_forms_answers", return_value=dict(EDITADO_OK))

    acc.update_incidence_seguimiento(FOLIO_INCIDENCIA, dict(SEGUIMIENTO_NUEVO), "Abierto")

    f = acc.incidence_fields
    answers = guardar.call_args.args[0]["answers"]
    faltan = [campo for campo in ("falla_generada_url", "placas", "marca") if f[campo] not in answers]
    assert not faltan, f"El seguimiento borra: {faltan}"


@pytest.mark.bug(1640)
def test_un_seguimiento_vacio_no_truena(accesos_no_api, mocker):
    """
    TB-395: si el seguimiento llega vacío (incidencias_sdk.py pone [] cuando
    no viene la llave), update_incidence_seguimiento responde un error claro
    y no guarda nada. Antes lo envolvía en [[]] y tronaba con AttributeError
    (lkf_back marcaría ese AttributeError como SKIPPED: se reporta con pytest.fail).
    Ticket 2611-1640.
    """
    acc = accesos_no_api
    guardar = seguimiento_simulado(acc, mocker, [dict(INCIDENCIA_CON_SEGUIMIENTO)])

    try:
        res = acc.update_incidence_seguimiento(FOLIO_INCIDENCIA, list(SEGUIMIENTO_VACIO), ESTATUS_ABIERTO)
    except AttributeError as e:
        pytest.fail(f"Un seguimiento vacío truena: {e}")
    assert res["status_code"] == 400
    guardar.assert_not_called()
