# coding: utf-8

"""Contratistas: filas que genera el motor de cumplimiento (ME-15) según las
fechas del contrato (hallazgo 2 del ensayo de la demo, 2026-12-08), cómo se
guarda el % sin requerimientos y la vigencia de una versión nueva (2026-12-15).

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


@pytest.mark.unit
@pytest.mark.target("con_pct")
def test_un_porcentaje_sin_requerimientos_deja_el_campo_vacio():
    """
    Un contrato o relación sin filas que apliquen no tiene % (None). Como
    patch_record reemplaza las answers completas, el % None se quita de las
    answers en vez de mandarse como null; los demás campos se conservan. Si
    falla, el anillo sigue en el 100 % viejo o se pierde otro campo del contrato.
    """
    from lkf_addons.accesos.contratistas_cumplimiento import con_pct

    antes = {"pct": 100, "pct_empleados": 100, "folio": "C-0014"}
    assert con_pct(antes, {"pct": 50, "pct_empleados": None}) == {"pct": 50, "folio": "C-0014"}
    assert con_pct({"folio": "C-0014"}, {"pct": None}) == {"folio": "C-0014"}
    assert con_pct(antes, {}) == antes


@pytest.mark.unit
@pytest.mark.target("upload_documento")
@pytest.mark.parametrize("vigencia_fin, esperado", [("2028-11-30", "2028-11-30"), (None, None)])
def test_version_nueva_guarda_su_propia_vigencia(accesos_no_api, mocker, vigencia_fin, esperado):
    """
    Subir Nueva Versión (reemplaza_id) no hereda la vigencia de la versión
    anterior: guarda la que manda el front (leída por la IA) o ninguna. Si
    falla, una licencia renovada sale Vencido con la fecha de la v1, o la
    vigencia nueva se pierde y el documento queda sin vencimiento.
    """
    acc = accesos_no_api
    f = acc.ctr_f["documentos_de_cumplimiento"]
    previo = {"_id": "doc", "answers": {
        f["dueno_empresa_id"]: CONTRATISTA, f["vigencia_fin"]: "2026-11-30",
        f["versiones"]: [{}], f["compartido_con"]: [{f["compartido_con_id"]: CLIENTE}],
        f["aprobaciones"]: [{f["aprobacion_cliente_id"]: CLIENTE, f["aprobacion_decision"]: "aprobado"}],
    }}
    mocker.patch.object(acc, "_doc_requiere_forma")
    mocker.patch.object(acc, "ctr_empresa_activa_id", return_value=CONTRATISTA)
    mocker.patch.object(acc, "_doc_visible", return_value=previo)
    mocker.patch.object(acc, "_doc_mismo_destino")
    mocker.patch.object(acc, "_doc_version", return_value={})
    mocker.patch.object(acc, "_doc_recalcular")
    mocker.patch.object(acc, "get_documento", return_value={})
    patch = mocker.patch.object(acc, "_ctr_patch")

    d = {"archivo": {"name": "licencia_v2.pdf", "file_url": "https://f001.backblazeb2.com/x.pdf"}, "reemplaza_id": "doc"}
    if vigencia_fin:
        d["vigencia_fin"] = vigencia_fin
    acc.upload_documento(d)

    guardado = patch.call_args[0][2]
    assert guardado.get(f["vigencia_fin"]) == esperado, "La versión nueva no guardó su propia vigencia"
    assert all(x[f["aprobacion_decision"]] == "pendiente" for x in guardado[f["aprobaciones"]])


@pytest.mark.unit
@pytest.mark.target("recalcular_contrato")
def test_contrato_que_se_queda_sin_requerimientos_borra_su_porcentaje(accesos_no_api, mocker):
    """
    Un contrato con 100 % guardado (de antes, cuando "nada aplica" era 100) que
    hoy no tiene filas que apliquen se vuelve a guardar sin los % (campo vacío)
    y conserva el resto de sus answers. Si falla, el anillo sigue en el 100 %
    viejo aunque el back ya calcule "Sin requerimientos".
    """
    from lkf_addons.accesos.contratistas_contratos import opt

    acc = accesos_no_api
    fc = acc.ctr_f["contratos_de_servicio"]
    pcts = [fc[k] for k in ("cumplimiento_pct", "cumplimiento_contrato_pct",
                            "cumplimiento_empleados_pct", "cumplimiento_periodicos_pct")]
    a = {fc["folio"]: "C-0099", fc["cliente_id"]: CLIENTE, fc["estatus"]: opt("En documentación"),
         **{k: 100 for k in pcts}}
    mocker.patch.object(acc, "_ctr_get", return_value={"_id": "contrato", "answers": a})
    mocker.patch.object(acc, "sync_es_espejo", return_value=False)
    mocker.patch.object(acc, "_cum_filas_contrato", return_value=[])
    mocker.patch.object(acc, "_cum_sincronizar", return_value={})
    mocker.patch.object(acc, "_ctr_find", return_value=[])
    mocker.patch.object(acc, "ctr_calcular_estatus", return_value="En documentación")
    mocker.patch.object(acc, "sync_cumplimiento_seguro", return_value=None)
    patch = mocker.patch.object(acc, "_ctr_patch")

    res = acc.recalcular_contrato("contrato")

    assert res["cumplimiento_pct"] is None
    assert patch.called, "No se guardó el contrato: el 100 % viejo se queda"
    guardado = patch.call_args[0][2]
    assert not any(k in guardado for k in pcts), "Quedó un % guardado en un contrato sin requerimientos"
    assert guardado[fc["folio"]] == "C-0099"
