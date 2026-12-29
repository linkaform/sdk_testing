# coding: utf-8

"""
Suplente del turno abierto en preprod (update_delete_suplente:
nombre-suplente.tsx): ponerlo y quitarlo, y revisar el registro del turno.
Notion: TB-130.
"""

import copy

import pytest

from lkf_modules.accesos.items.scripts.Accesos.accesos_testing import do_checkin, do_checkout
from .fixtures import accesos_turnos_api  # noqa: F401
from ..data.turns_data import TURN_DATA_10, SUPLENTE_INTEGRACION


@pytest.mark.integration
@pytest.mark.bug(1577)
def test_quitar_el_nombre_del_suplente_lo_borra_del_turno(accesos_turnos_api):
    """
    TB-130: con el turno abierto y un suplente guardado, quitar el nombre del
    suplente (update_delete_suplente con nombre vacío) debe dejar el turno sin
    suplente. Ticket 2610-1577: el suplente vive en el grupo de guardias y
    update_delete_suplente lo manda al nivel principal del registro, así que
    no se guarda ni se borra.
    """
    acc = accesos_turnos_api
    user_id = acc.user["user_id"]
    turno = do_checkin(acc, copy.deepcopy(TURN_DATA_10))
    assert turno.get("status_code") in (200, 201, 202), f"No se pudo abrir el turno: {turno}"
    checkin_id = turno["json"]["id"]

    try:
        acc.update_delete_suplente(SUPLENTE_INTEGRACION)
        # El suplente vive en el grupo de guardias del turno: se lee como lo
        # regresa el estado del turno, no del nivel principal del registro.
        con_suplente = acc.get_employee_checkin_status(user_id, as_shift=True).get(user_id, {}).get("nombre_suplente")
        assert con_suplente == SUPLENTE_INTEGRACION, f"El suplente no se guardó: quedó {con_suplente!r}"

        acc.update_delete_suplente("")

        sin_suplente = acc.get_employee_checkin_status(user_id, as_shift=True).get(user_id, {}).get("nombre_suplente")
        assert not sin_suplente, f"El suplente sigue en el turno: {sin_suplente!r}"
    finally:
        do_checkout(acc, {
            "location": TURN_DATA_10["location"],
            "area": TURN_DATA_10["area"],
            "checkin_id": checkin_id,
            "guards": [],
            "forzar": True,
            "comments": "Cierre de la prueba del suplente",
        })
