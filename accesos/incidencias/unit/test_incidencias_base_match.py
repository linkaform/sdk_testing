# coding: utf-8

"""
Filtro de la lista de incidencias (incidencias_base_match en Sanic): cómo
arma el match con lo que manda el front.
Notion: TB-396.
"""

import pytest

from ..data.incidencias_data import (
    LOCATION,
    OTRA_UBICACION,
    ESTATUS_ABIERTAS,
    PRIORIDAD_CON_ACENTO,
)

pytestmark = pytest.mark.back("sanic")


@pytest.mark.unit
@pytest.mark.target("incidencias_base_match")
def test_filtro_de_la_lista_normaliza_estatus_ubicaciones_y_prioridad(accesos_no_api, mocker):
    """
    TB-396: el estatus y la prioridad se guardan en minúsculas y sin acentos,
    así que el filtro debe normalizar lo que manda el front. Con varias
    ubicaciones del header usa $in y con una, igualdad; Todos no filtra por
    estatus. Si no, Abiertas o Crítica salen vacías aunque haya incidencias.
    """
    acc = accesos_no_api
    mocker.patch.object(acc, "get_visible_user_ids", return_value=None)
    f = acc.incidence_fields
    estatus = f"answers.{f['estatus']}"
    ubicacion = f"answers.{f['ubicacion_incidencia_catalog']}.{f['ubicacion_incidencia']}"
    prioridad = f"answers.{f['prioridad_incidencia']}"

    abiertas = acc.incidencias_base_match([LOCATION, OTRA_UBICACION], prioridades=[PRIORIDAD_CON_ACENTO], status=ESTATUS_ABIERTAS)
    todos = acc.incidencias_base_match(LOCATION)

    assert abiertas[estatus] == "abierto"
    assert abiertas[prioridad] == {"$in": ["critica"]}
    assert abiertas[ubicacion] == {"$in": [LOCATION, OTRA_UBICACION]}
    assert estatus not in todos, f"Todos filtra por estatus: {todos.get(estatus)}"
    assert todos[ubicacion] == LOCATION
