# coding: utf-8

"""
Registro de asistencia del guardia al abrir y cerrar su turno (do_checkin y
do_checkout: Iniciar y Cerrar turno de la caseta).
Notion: TB-131. Ticket 2612-1986.
"""

import copy

import pytest

from lkf_modules.accesos.items.scripts.Accesos.accesos_testing import do_checkin, do_checkout
from .fixtures import accesos_turnos_api  # noqa: F401
from ..data.turns_data import TURN_DATA_10, FOTO_CIERRE_TURNO


@pytest.mark.integration
@pytest.mark.bug(1986)
def test_abrir_y_cerrar_turno_registra_la_asistencia_del_guardia(accesos_turnos_api):
    """
    TB-131: al abrir el turno se crea el registro de asistencia del guardia
    con la foto de entrada; al cerrarlo, ese mismo registro debe quedar
    cerrado con la foto y la fecha de cierre. Si no, el Reporte de
    Asistencias no sabe a qué hora salió el guardia.
    """
    acc = accesos_turnos_api
    f, cf = acc.f, acc.checkin_fields
    location, area = TURN_DATA_10["location"], TURN_DATA_10["area"]
    turno = do_checkin(acc, copy.deepcopy(TURN_DATA_10))
    assert turno.get("status_code") in (200, 201, 202), f"No se pudo abrir el turno: {turno}"
    checkin_id = turno["json"]["id"]

    try:
        abiertas = acc.search_guard_asistance(location, area, acc.user["user_id"])
        assert abiertas, "Al abrir el turno no quedó registro de asistencia abierto"
        asistencia_id = abiertas[0]
    finally:
        cierre = do_checkout(acc, {
            "location": location,
            "area": area,
            "checkin_id": checkin_id,
            "guards": [],
            "fotografia": FOTO_CIERRE_TURNO,
            "comments": "Cierre de la prueba de asistencia",
        })
    assert cierre.get("status_code") in (200, 201, 202), f"No se pudo cerrar el turno: {cierre}"

    asistencia = acc.get_record_by_id(asistencia_id)["answers"]
    assert asistencia.get(f["image_checkin"]) == TURN_DATA_10["fotografia"], "La asistencia no guardó la foto de entrada"
    assert asistencia.get(cf["checkin_type"]) == "cerrar_turno", f"La asistencia quedó como {asistencia.get(cf['checkin_type'])!r}"
    assert asistencia.get(f["foto_cierre_turno"]) == FOTO_CIERRE_TURNO, "La asistencia no guardó la foto de cierre"
    assert asistencia.get(f["fecha_cierre_turno"]), "La asistencia no tiene fecha de cierre"
