# coding: utf-8

"""Contadores de la bitácora con varias ubicaciones elegidas. Se corren a mano."""

import pytest

pytestmark = pytest.mark.back("sanic")


@pytest.mark.unit
@pytest.mark.target("get_page_stats")
def test_se_cuentan_todas_las_ubicaciones_elegidas(accesos_no_api, mocker):
    """La lista se comparaba tal cual con el nombre y salía 0."""
    acc = accesos_no_api
    consultas = []
    mocker.patch.object(acc, "cr", mocker.Mock(**{"aggregate.side_effect": lambda q, **k: consultas.append(q) or []}))
    acc.get_page_stats("", ["Planta A", "Planta B"], "Bitacoras")
    campo = f"answers.{acc.bitacora_fields['ubicacion']}"
    ubicaciones = [q[0]["$match"][campo] for q in consultas if campo in q[0]["$match"]]
    assert ubicaciones and all(u == {"$in": ["Planta A", "Planta B"]} for u in ubicaciones)
