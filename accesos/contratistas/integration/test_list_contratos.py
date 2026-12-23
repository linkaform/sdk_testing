# coding: utf-8

"""Contratistas: list_contratos completo contra la cuenta (solo lectura).

Los unitarios cubren cada pieza; aquí se revisa la lista entera con contratos
reales: visibilidad, páginas, filtros, búsqueda y estatus de la relación. No escribe
nada. Se corre igual que test_espejo_relaciones.py, con josepato activa:

    LKF_BACK=sanic pytest contratistas/integration -m integration --allow-prod-integration
"""

import pytest

pytestmark = [pytest.mark.back("sanic"), pytest.mark.integration]


@pytest.fixture
def acc(accesos_api, mocker):
    if not getattr(accesos_api, "CONTRATOS_FORM", None):
        pytest.skip("La forma Contratos de servicio no está instalada en la cuenta activa")
    propia = accesos_api.ctr_empresa_propia()
    if not propia:
        pytest.skip("La cuenta activa no tiene empresa propia")
    mocker.patch.object(accesos_api, "ctr_empresa_activa_id", return_value=str(propia["_id"]))
    return accesos_api


@pytest.fixture
def todos(acc):
    res = acc.list_contratos(limit=200)
    if res["total"] < 2:
        pytest.skip("La cuenta no tiene contratos suficientes")
    assert len(res["items"]) == min(res["total"], 200)
    return res["items"]


@pytest.mark.target("list_contratos")
def test_solo_salen_contratos_de_mi_empresa_con_sus_datos(acc, todos):
    """
    Cada contrato es de la empresa activa y trae los datos que pinta la lista. Si
    falla, una empresa ve contratos ajenos o la tabla sale con huecos.
    """
    mia = acc.ctr_empresa_activa_id()
    for c in todos:
        assert mia in (c["cliente"]["id"], c["contratista"]["id"]), c["folio"]
        assert c["folio"] and c["relacion"], c["id"]
        assert c["relacion_estatus"] in ("Activo", "Inactivo"), c["folio"]
        assert c == {**acc.get_contrato(c["id"]), "relacion_estatus": c["relacion_estatus"]}, "La lista y el detalle difieren"


@pytest.mark.target("list_contratos")
def test_las_paginas_no_repiten_ni_pierden_contratos(acc, todos):
    """Juntar las páginas da la misma lista, en el mismo orden."""
    total = len(todos)
    juntos = []
    for offset in range(0, total, 3):
        pagina = acc.list_contratos(limit=3, offset=offset)
        assert pagina["total"] >= total
        juntos += [c["id"] for c in pagina["items"]]
    assert juntos[:total] == [c["id"] for c in todos]


@pytest.mark.target("list_contratos")
def test_los_filtros_regresan_lo_mismo_que_filtrar_a_mano(acc, todos):
    """
    Relación, estatus y rango de fin, contra los mismos contratos filtrados aquí. Si
    falla, el contador de una pestaña no cuadra con lo que lista.
    """
    if acc.list_contratos(limit=1)["total"] > 200:
        pytest.skip("Con más de 200 contratos no se puede comparar completo")
    c = todos[0]

    def ids(**filtros):
        return sorted(x["id"] for x in acc.list_contratos(limit=200, **filtros)["items"])

    assert ids(relacion_id=c["relacion"]) == sorted(x["id"] for x in todos if x["relacion"] == c["relacion"])
    assert ids(estatus=[c["estatus"]]) == sorted(x["id"] for x in todos if x["estatus"] == c["estatus"])
    assert ids(fin_desde=c["fin"], fin_hasta=c["fin"]) == sorted(x["id"] for x in todos if x["fin"][:10] == c["fin"][:10])


@pytest.mark.target("list_contratos")
def test_la_busqueda_encuentra_por_folio_sin_importar_mayusculas(acc, todos):
    """Y un texto con signos de expresión regular no truena ni trae todo."""
    c = todos[0]
    assert c["id"] in [x["id"] for x in acc.list_contratos(search=c["folio"].lower(), limit=200)["items"]]
    assert acc.list_contratos(search="(.*[sin cerrar")["total"] == 0
