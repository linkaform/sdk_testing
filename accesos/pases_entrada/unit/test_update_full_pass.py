# coding: utf-8

"""
Editar un pase (update_full_pass, "Editar pase de entrada" de la lista de
pases) sin tocar la cuenta: se simula lo que la función consulta fuera y el
guardado, y se revisa cómo quedan los vehículos y equipos del pase.
Notion: TB-420.
"""

from .helpers import editar_pase_simulado
from ..data.pases_entrada_data import FOLIO_PASE_UNIT, ID_PASE_UNIT, VEHICULO_CON_FOTO


def test_editar_un_pase_conserva_la_foto_de_sus_vehiculos(accesos_no_api, mocker):
    """
    TB-420: el front manda los vehículos del pase con su foto al guardar la
    edición; si update_full_pass rearma el grupo sin la foto, editar
    cualquier dato del pase borra la foto de todos sus vehículos.
    """
    acc = accesos_no_api
    guardar = editar_pase_simulado(acc, mocker)

    acc.update_full_pass({"grupo_vehiculos": [dict(VEHICULO_CON_FOTO)]}, folio=FOLIO_PASE_UNIT, qr_code=ID_PASE_UNIT)

    vehiculo = guardar.call_args.args[0]["answers"][acc.mf["grupo_vehiculos"]][0]
    assert vehiculo[acc.mf["placas_vehiculo"]] == VEHICULO_CON_FOTO["placas"]
    assert vehiculo.get(acc.mf["foto_vehiculo"]) == VEHICULO_CON_FOTO["foto_vehiculo"], "Editar el pase borró la foto del vehículo"
