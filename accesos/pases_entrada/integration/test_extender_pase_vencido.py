# coding: utf-8

"""
Extender un pase vencido desde Editar pase (update_full_pass) en lugar de
crear uno nuevo, y darle acceso en caseta (do_access).
Notion: TB-427.
"""

import pytest

from .fixtures_api import *
from .helpers import (
    crear_pase,
    completar_pase_activo,
    fecha_str,
    hacer_salida,
    pase_de_la_lista,
    payload_editar_pase,
)
from ..data.pases_entrada_data import (
    DIAS_VENCIDO_DESDE,
    DIAS_VENCIDO_HASTA,
    DIAS_EXTENSION_HASTA,
    ESTATUS_VENCIDO,
    ESTATUS_ACTIVO,
)


@pytest.mark.integration
def test_extender_un_pase_vencido_le_vuelve_a_dar_acceso(acceso_obj, mock_pase_do_access):
    """
    TB-427: los clientes no crean un pase nuevo cuando el visitante vuelve
    después de su vigencia; editan el mismo pase y le extienden la fecha
    "hasta". El pase debe volver a activo y dejarlo entrar en caseta. Las
    fechas al pasado solo simulan que el pase ya se venció.
    """
    folio = crear_pase(acceso_obj, mock_pase_do_access)
    completar_pase_activo(acceso_obj, folio)
    desde = fecha_str(DIAS_VENCIDO_DESDE)
    res = acceso_obj.update_pass({"fecha_desde_visita": desde, "fecha_desde_hasta": fecha_str(DIAS_VENCIDO_HASTA)}, folio)
    assert res.get("status_code") == 202, f"No se pudo vencer el pase {folio}: {res}"
    assert acceso_obj.get_detail_access_pass(folio).get("estatus") == ESTATUS_VENCIDO

    pase = pase_de_la_lista(acceso_obj, folio, mock_pase_do_access["nombre"])
    assert pase, f"El pase {folio} no aparece en la lista para editarlo"
    cambios = {
        "nombre": pase.get("nombre") or mock_pase_do_access["nombre"],
        "empresa": pase.get("empresa") or "",
        "fecha_desde_visita": desde,
        "fecha_desde_hasta": fecha_str(DIAS_EXTENSION_HASTA),
    }
    res = acceso_obj.update_full_pass(
        payload_editar_pase(acceso_obj, pase, cambios),
        folio=pase["folio"],
        qr_code=folio,
        location=pase["ubicacion"],
    )
    assert res.get("status_code") in (200, 201, 202), f"No se pudo extender el pase: {res}"

    estatus = acceso_obj.get_detail_access_pass(folio).get("estatus")
    assert estatus == ESTATUS_ACTIVO, f"Al extender la vigencia el pase quedó '{estatus}'"

    entrada = acceso_obj.do_access(folio, DO_ACCESS_LOCATION, DO_ACCESS_AREA, {})
    assert entrada.get("status_code") in (200, 201, 202), f"El pase extendido no pudo entrar: {entrada}"
    hacer_salida(acceso_obj, folio, DO_ACCESS_LOCATION, DO_ACCESS_AREA)
