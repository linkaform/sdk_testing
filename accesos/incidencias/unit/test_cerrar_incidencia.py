# coding: utf-8

"""
Cerrar una incidencia (botón Cerrar incidencia del detalle; update_incidence
y _tiempo_cierre_answers en Sanic) sin tocar la cuenta: se simula cuándo se
creó la incidencia y el guardado, y se revisa qué se manda a guardar.
Notion: TB-391 y TB-392.
"""

from datetime import datetime, timedelta, timezone

import pytest

from .helpers import editar_simulado
from ..data.incidencias_data import (
    FOLIO_INCIDENCIA,
    INCIDENCIA_ANTES,
    CERRAR_DESDE_DETALLE,
    CREADA_HACE,
    TIEMPO_CIERRE_CALCULADO,
)

pytestmark = pytest.mark.back("sanic")


def creada_hace(acc, mocker):
    """Simula que la incidencia se creó hace CREADA_HACE."""
    creada = datetime.now(timezone.utc) - timedelta(**CREADA_HACE)
    return mocker.patch.object(acc, "_incidencia_creada_en", return_value=creada)


@pytest.mark.unit
@pytest.mark.target("_tiempo_cierre_answers")
def test_cerrar_una_incidencia_abierta_calcula_el_tiempo_al_cierre(accesos_no_api, mocker):
    """
    TB-391: al pasar una incidencia abierta a cerrado se guarda en "Tiempo
    transcurrido al cierre" cuánto tardó desde que se creó, en texto legible.
    Es lo que el detalle muestra de una incidencia cerrada.
    """
    acc = accesos_no_api
    creada_hace(acc, mocker)

    res = acc._tiempo_cierre_answers(dict(INCIDENCIA_ANTES), "cerrado")

    f = acc.incidence_fields
    assert res[f["tiempo_transcurrido_cierre"]] == TIEMPO_CIERRE_CALCULADO
    assert res[f["fecha_cierre"]], "Al cerrar no se guardó la fecha de cierre"


@pytest.mark.unit
@pytest.mark.target("update_incidence", "_tiempo_cierre_answers")
def test_cerrar_desde_el_detalle_guarda_el_estatus_cerrado_y_registra_el_historial(accesos_no_api, mocker):
    """
    TB-392: el botón Cerrar incidencia manda la incidencia completa con
    estatus "cerrado". update_incidence debe guardarla cerrada, con el tiempo
    al cierre calculado, y registrar el cambio en el historial con la versión
    de antes. Si no, la incidencia sigue saliendo en Abiertas.
    """
    acc = accesos_no_api
    mocks = editar_simulado(acc, mocker)
    creada_hace(acc, mocker)

    acc.update_incidence(dict(CERRAR_DESDE_DETALLE), FOLIO_INCIDENCIA)

    f = acc.incidence_fields
    answers = mocks["guardar"].call_args.args[0]["answers"]
    assert answers[f["estatus"]] == "cerrado"
    assert answers[f["tiempo_transcurrido_cierre"]] == TIEMPO_CIERRE_CALCULADO
    mocks["historial"].assert_called_once_with(INCIDENCIA_ANTES, folio=FOLIO_INCIDENCIA)
