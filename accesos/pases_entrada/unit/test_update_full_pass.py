# coding: utf-8

"""
Editar un pase (update_full_pass, "Editar pase de entrada" de la lista de
pases) sin tocar la cuenta: se simula lo que la función consulta fuera y el
guardado, y se revisa cómo quedan los vehículos y equipos del pase.
Notion: TB-420 y TB-421.
"""

import pytest

from .helpers import editar_pase_simulado
from ..data.pases_entrada_data import FOLIO_PASE_UNIT, ID_PASE_UNIT, VEHICULO_CON_FOTO, EQUIPO_CON_FOTO


@pytest.mark.bug(1698)
def test_editar_un_pase_conserva_la_foto_de_sus_vehiculos(accesos_no_api, mocker):
    """
    TB-420: el front manda los vehículos del pase con su foto al guardar la
    edición; si update_full_pass rearma el grupo sin la foto, editar
    cualquier dato del pase borra la foto de todos sus vehículos.
    Ticket 2611-1698.
    """
    acc = accesos_no_api
    guardar = editar_pase_simulado(acc, mocker)

    acc.update_full_pass({"grupo_vehiculos": [dict(VEHICULO_CON_FOTO)]}, folio=FOLIO_PASE_UNIT, qr_code=ID_PASE_UNIT)

    vehiculo = guardar.call_args.args[0]["answers"][acc.mf["grupo_vehiculos"]][0]
    assert vehiculo[acc.mf["placas_vehiculo"]] == VEHICULO_CON_FOTO["placas"]
    assert vehiculo.get(acc.mf["foto_vehiculo"]) == VEHICULO_CON_FOTO["foto_vehiculo"], "Editar el pase borró la foto del vehículo"


@pytest.mark.bug(1698)
def test_editar_un_pase_conserva_la_foto_de_sus_equipos(accesos_no_api, mocker):
    """
    TB-421: igual que con los vehículos, el front manda los equipos con su
    foto; si update_full_pass rearma el grupo sin ella, editar el pase borra
    la foto de todos sus equipos.
    Ticket 2611-1698.
    """
    acc = accesos_no_api
    guardar = editar_pase_simulado(acc, mocker)

    acc.update_full_pass({"grupo_equipos": [dict(EQUIPO_CON_FOTO)]}, folio=FOLIO_PASE_UNIT, qr_code=ID_PASE_UNIT)

    equipo = guardar.call_args.args[0]["answers"][acc.mf["grupo_equipos"]][0]
    assert equipo[acc.mf["numero_serie"]] == EQUIPO_CON_FOTO["serie"]
    assert equipo.get(acc.mf["foto_equipo"]) == EQUIPO_CON_FOTO["foto_equipo"], "Editar el pase borró la foto del equipo"
