# coding: utf-8

"""Contratistas: filas que genera el motor de cumplimiento (ME-15) según las
fechas del contrato. Hallazgo 2 del ensayo de la demo (2026-12-08).

Unitarios de la sección que no están en test_unit_cases.py (máximo 10):
se corren a mano.
"""

import pytest

from ..data.contratistas_data import (
    CLIENTE,
    CONTRATISTA,
    REQUERIMIENTO_ID,
    REQ_MENSUAL,
    REQ_VIGENCIA,
)
from .test_unit_cases import hoy_fijo

pytestmark = pytest.mark.back("sanic")

SERVICIO_ID = "6900000000000000000000d1"
REQ_MENSUAL_ID = "6900000000000000000000f2"


def contrato(acc, inicio, fin):
    """Contrato con un servicio que pide un requerimiento único y uno mensual."""
    f = acc.ctr_f["contratos_de_servicio"]
    return {"_id": "contrato", "answers": {
        f["inicio"]: inicio, f["fin"]: fin,
        f["relacion_id"]: "relacion", f["cliente_id"]: CLIENTE,
        f["contratista_id"]: CONTRATISTA, f["contratista"]: "Contratista",
        f["servicios"]: [{f["servicio_id"]: SERVICIO_ID}],
    }}


def cache_reqs():
    req = {"nombre": "", "ambito": "Empresa", "limitante": True}
    return {
        f"rec:{SERVICIO_ID}": [REQUERIMIENTO_ID, REQ_MENSUAL_ID],
        f"req:{REQUERIMIENTO_ID}": {**req, **REQ_VIGENCIA, "id": REQUERIMIENTO_ID},
        f"req:{REQ_MENSUAL_ID}": {**req, **REQ_MENSUAL, "id": REQ_MENSUAL_ID},
    }


@pytest.mark.unit
@pytest.mark.target("_cum_filas_contrato")
def test_contrato_que_empieza_el_anio_siguiente_pide_sus_documentos_desde_hoy(accesos_no_api, mocker):
    """
    Hallazgo 2 del ensayo: un contrato que empieza en un año futuro no tenía
    ninguna fila de cumplimiento (el motor solo veía el año en curso), así que
    salía 100 % sin requerimientos y el contratista no tenía dónde subir
    nada. Ahora genera los periodos de su primer año: el único con la fecha
    de inicio y los mensuales de ese año. Si falla, un contrato a futuro no
    pide documentos.
    """
    acc = accesos_no_api
    hoy_fijo(acc, mocker)  # 2026-06-15

    filas = acc._cum_filas_contrato(contrato(acc, "2027-03-01", "2027-12-31"), cache_reqs())

    claves = {(fl["requerimiento"]["id"], fl["periodo"]["clave"]) for fl in filas}
    assert (REQUERIMIENTO_ID, "unico") in claves, "El requerimiento único no salió para el contrato a futuro"
    mensuales = sorted(c for r, c in claves if r == REQ_MENSUAL_ID)
    assert mensuales == [f"2027-{m:02d}" for m in range(3, 13)]
    unico = next(fl for fl in filas if fl["periodo"]["clave"] == "unico")
    assert unico["periodo"]["inicio"] == "2027-03-01"


@pytest.mark.unit
@pytest.mark.target("_cum_filas_contrato")
def test_contratos_del_anio_en_curso_o_pasados_no_cambian(accesos_no_api, mocker):
    """
    Lo de los contratos a futuro no mueve a los demás: uno que empezó antes
    sigue pidiendo los periodos del año en curso, y uno que ya terminó el año
    pasado no genera filas. Si falla, la matriz pide documentos de otro año.
    """
    acc = accesos_no_api
    hoy_fijo(acc, mocker)  # 2026-06-15

    filas = acc._cum_filas_contrato(contrato(acc, "2025-11-01", "2027-02-28"), cache_reqs())
    mensuales = sorted(fl["periodo"]["clave"] for fl in filas if fl["requerimiento"]["id"] == REQ_MENSUAL_ID)
    assert mensuales == [f"2026-{m:02d}" for m in range(1, 13)]

    assert acc._cum_filas_contrato(contrato(acc, "2025-01-01", "2025-12-31"), cache_reqs()) == []
