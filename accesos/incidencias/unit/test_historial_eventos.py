# coding: utf-8

"""
Eventos del historial de una incidencia (_historial_eventos en Sanic): qué
cambios entre dos versiones se registran.
Notion: TB-399.
"""

import pytest

from ..data.incidencias_data import (
    HISTORIAL_ABIERTA,
    HISTORIAL_CERRADA,
    HISTORIAL_ABIERTA_MINUSCULAS,
)

pytestmark = pytest.mark.back("sanic")


@pytest.mark.unit
@pytest.mark.target("_historial_eventos")
def test_historial_detecta_el_cambio_de_estatus_y_no_cuenta_las_mayusculas(accesos_no_api):
    """
    TB-399: pasar de Abierto a Cerrado debe quedar en el historial con el
    estatus anterior y el nuevo. De 'abierto' a 'Abierto' no cambió nada y no
    debe registrar ningún evento; si no, el historial se llena de cambios
    falsos cada vez que se edita.
    """
    acc = accesos_no_api

    cierre = acc._historial_eventos(dict(HISTORIAL_ABIERTA), dict(HISTORIAL_CERRADA))
    sin_cambio = acc._historial_eventos(dict(HISTORIAL_ABIERTA_MINUSCULAS), dict(HISTORIAL_ABIERTA))

    estatus = [e for e in cierre if e[0] == "estatus"]
    assert len(estatus) == 1, f"Eventos del cierre: {cierre}"
    assert estatus[0][3:] == (HISTORIAL_ABIERTA["estatus"], HISTORIAL_CERRADA["estatus"])
    assert sin_cambio == [], f"Cambiar solo mayúsculas registró: {sin_cambio}"
