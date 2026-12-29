# coding: utf-8

"""
Selector de dirección de los modales de área (get_catalog_direcciones en
Sanic) con el catálogo de contacto simulado.
Notion: TB-387.
"""

import pytest

from ..data.areas_data import (
    ESTATUS_CONTACTO_ID,
    CONTACTOS_CATALOGO,
)

pytestmark = pytest.mark.back("sanic")


@pytest.mark.unit
@pytest.mark.target("get_catalog_direcciones")
def test_catalogo_de_direcciones_omite_los_contactos_inactivos_y_ordena(accesos_no_api, mocker):
    """
    TB-387: el selector solo debe ofrecer contactos activos (sin estatus
    cuenta como activo) y en orden alfabético.
    """
    acc = accesos_no_api
    nombre = acc.f["nombre_direccion"]
    filas = [{nombre: c["nombre"], ESTATUS_CONTACTO_ID: c["estatus"]} for c in CONTACTOS_CATALOGO]
    mocker.patch.object(acc.lkf_api, "search_catalog", return_value=filas)

    res = acc.get_catalog_direcciones()

    assert [d["nombre_direccion"] for d in res] == ["Alfa Planta QA", "Zeta Oficinas QA"]
