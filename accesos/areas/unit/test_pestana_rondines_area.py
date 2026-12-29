# coding: utf-8

"""
Pestaña Rondines del detalle de un área (get_rondines_by_area en Sanic) sin
tocar la cuenta: se simulan el área y la consulta y se revisa el filtro y el
paginado.
Notion: TB-386.
"""

import copy

import pytest

from ..data.areas_data import (
    AREA,
    LOCATION,
    AREA_RECORD_ID,
    AREA_DETALLE,
    TOTAL_RONDINES_AREA,
    PAGINA_RONDINES,
    RONDINES_DEL_AREA,
)

pytestmark = pytest.mark.back("sanic")


@pytest.mark.unit
@pytest.mark.target("get_rondines_by_area")
def test_pestana_rondines_filtra_por_nombre_y_ubicacion_y_pagina_con_el_total(accesos_no_api, mocker):
    """
    TB-386: la bitácora guarda solo el nombre del área, así que la búsqueda
    va por nombre y ubicación. Con 30 rondines y la página 2 de 10 se salta
    10, trae 10 y reporta 3 páginas.
    """
    acc = accesos_no_api
    mocker.patch.object(acc, "get_area_by_id", return_value=dict(AREA_DETALLE))
    cr = mocker.MagicMock()
    mocker.patch.object(acc, "cr", cr, create=True)
    mocker.patch.object(
        acc, "format_cr",
        side_effect=[[{"total": TOTAL_RONDINES_AREA}], copy.deepcopy(RONDINES_DEL_AREA)],
    )

    res = acc.get_rondines_by_area(AREA_RECORD_ID, **PAGINA_RONDINES)

    filtro = cr.aggregate.call_args_list[0].args[0][0]["$match"]
    assert AREA in filtro.values() and LOCATION in filtro.values(), f"Filtro: {filtro}"
    consulta = cr.aggregate.call_args_list[1].args[0]
    assert {"$skip": PAGINA_RONDINES["skip"]} in consulta and {"$limit": PAGINA_RONDINES["limit"]} in consulta
    assert [r["folio"] for r in res["records"]] == [r["folio"] for r in RONDINES_DEL_AREA]
    assert (res["total_records"], res["total_pages"], res["actual_page"]) == (TOTAL_RONDINES_AREA, 3, 2)
