# coding: utf-8

"""
Lista paginada de incidencias (get_list_incidences con limit y skip en
Sanic) con la consulta simulada.
Notion: TB-397.
"""

import copy

import pytest

from ..data.incidencias_data import (
    LOCATION,
    TOTAL_INCIDENCIAS,
    PAGINA_INCIDENCIAS,
    INCIDENCIAS_DE_LA_PAGINA,
)

pytestmark = pytest.mark.back("sanic")


@pytest.mark.unit
@pytest.mark.target("get_list_incidences")
def test_lista_paginada_regresa_total_paginas_y_registros(accesos_no_api, mocker):
    """
    TB-397: con 30 incidencias y la página 2 de 10, la lista se salta 10,
    trae 10 y reporta 3 páginas, con el estatus y la gravedad como los
    muestra la tabla. Si el total o la página salen mal, el paginador de la
    tabla deja incidencias sin poder verse.
    """
    acc = accesos_no_api
    mocker.patch.object(acc, "get_visible_user_ids", return_value=None)
    cr = mocker.MagicMock()
    cr.aggregate.side_effect = [[{"total": TOTAL_INCIDENCIAS}], copy.deepcopy(INCIDENCIAS_DE_LA_PAGINA)]
    mocker.patch.object(acc, "cr", cr, create=True)
    mocker.patch.object(acc, "format_cr_result", side_effect=lambda r: list(r))
    mocker.patch.object(acc, "format_cr", side_effect=lambda r: list(r))

    res = acc.get_list_incidences(LOCATION, "", **PAGINA_INCIDENCIAS)

    consulta = cr.aggregate.call_args_list[1].args[0]
    assert {"$skip": PAGINA_INCIDENCIAS["skip"]} in consulta and {"$limit": PAGINA_INCIDENCIAS["limit"]} in consulta
    assert (res["total_records"], res["total_pages"], res["actual_page"]) == (TOTAL_INCIDENCIAS, 3, 2)
    assert [r["folio"] for r in res["records"]] == [r["folio"] for r in INCIDENCIAS_DE_LA_PAGINA]
    assert [r["estatus"] for r in res["records"]] == ["Abierto", "Cerrado"]
    assert [r["prioridad_incidencia"] for r in res["records"]] == ["Critica", "Leve"]
