# coding: utf-8

"""Contratistas: filas que genera el motor de cumplimiento (ME-15) según las
fechas del contrato (hallazgo 2 del ensayo de la demo, 2026-12-08), cómo se
guarda el % sin requerimientos, la vigencia de una versión nueva (2026-12-15)
y un documento del empleado que cubre todos sus contratos (2612-1870).

Unitarios de la sección que no están en test_unit_cases.py (máximo 10):
se corren a mano.
"""

import pytest

from ..data.contratistas_data import (
    CLIENTE,
    OTRO_CLIENTE,
    CONTRATISTA,
    REQUERIMIENTO_ID,
    REQ_MENSUAL,
    REQ_VIGENCIA,
)
from .ayudas_documentos import REQ, con_requerimiento, lectura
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


def vigencia_de_la_version_nueva(acc, mocker, **extra):
    """
    Subir Nueva Versión (reemplaza_id) no hereda la vigencia de la versión
    anterior: guarda la que manda el front (leída por la IA) o ninguna. Si
    falla, una licencia renovada sale Vencido con la fecha de la v1, o la
    vigencia nueva se pierde y el documento queda sin vencimiento.
    """
    f = acc.ctr_f["documentos_de_cumplimiento"]
    previo = {"_id": "doc", "answers": {
        f["dueno_empresa_id"]: CONTRATISTA, f["vigencia_fin"]: "2026-11-30", f["requerimiento_id"]: REQ,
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
    mocker.patch.object(acc, "get_umbral_ia", return_value={"umbral": None})
    patch = mocker.patch.object(acc, "_ctr_patch")

    acc.upload_documento({"archivo": {"name": "licencia_v2.pdf", "file_url": "https://f001.backblazeb2.com/x.pdf"},
                          "reemplaza_id": "doc", **extra})

    guardado = patch.call_args[0][2]
    assert all(x[f["aprobacion_decision"]] == "pendiente" for x in guardado[f["aprobaciones"]])
    return guardado.get(f["vigencia_fin"])


@pytest.mark.unit
@pytest.mark.target("upload_documento")
def test_una_version_nueva_guarda_su_propia_vigencia(accesos_no_api, mocker):
    """El front manda la vigencia que leyó la IA."""
    assert vigencia_de_la_version_nueva(accesos_no_api, mocker, vigencia_fin="2028-11-30") == "2028-11-30"


@pytest.mark.unit
@pytest.mark.target("upload_documento")
def test_una_version_nueva_sin_vigencia_no_hereda_la_anterior(accesos_no_api, mocker):
    """El front no manda vigencia: queda sin ella, no con la de la v1."""
    assert vigencia_de_la_version_nueva(accesos_no_api, mocker) is None


def vence_al_subir(acc, mocker, vigencia=(30, "días"), **extra):
    """Si queda sin vencimiento y una persona lo aprueba, la caseta lo cuenta para siempre."""
    con_requerimiento(acc, mocker, vigencia)
    return vigencia_de_la_version_nueva(acc, mocker, **extra)


@pytest.mark.unit
@pytest.mark.target("upload_documento", "_doc_poner_vencimiento")
def test_al_subirlo_vence_segun_su_emision_y_el_requerimiento(accesos_no_api, mocker):
    """10 de junio + 30 días. El front no manda vencimiento, solo la lectura."""
    assert vence_al_subir(accesos_no_api, mocker, lectura_ia=lectura()) == "2026-07-10"


@pytest.mark.unit
@pytest.mark.target("upload_documento", "_doc_poner_vencimiento")
def test_al_subirlo_se_respeta_el_vencimiento_capturado(accesos_no_api, mocker):
    """El cálculo es solo para el que viene vacío."""
    assert vence_al_subir(accesos_no_api, mocker, lectura_ia=lectura(), vigencia_fin="2026-08-01") == "2026-08-01"


@pytest.mark.unit
@pytest.mark.target("upload_documento", "_doc_poner_vencimiento")
def test_al_subirlo_un_permanente_queda_sin_vencimiento(accesos_no_api, mocker):
    """El requerimiento no pide vigencia."""
    assert vence_al_subir(accesos_no_api, mocker, vigencia=None, lectura_ia=lectura()) is None


@pytest.mark.unit
@pytest.mark.target("upload_documento", "_doc_poner_vencimiento")
def test_al_subirlo_no_se_calcula_si_el_archivo_trae_otro_vencimiento(accesos_no_api, mocker):
    """El calculado taparía el del archivo."""
    assert vence_al_subir(accesos_no_api, mocker, lectura_ia=lectura(trae_vencimiento=True)) is None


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


# 2612-1870: un documento del empleado cubre todos sus contratos.
CONTRATISTA_B = "6900000000000000000000a2"
EMPLEADO_A = "6900000000000000000000e4"
EMPLEADO_B = "6900000000000000000000e5"


def fila_ine(contrato_id, contratista_id, empleado_id):
    """Fila Persona del requerimiento INE (del catálogo del cliente) en un contrato."""
    return {"relacion": {"id": f"rel-{contratista_id}", "nombre": ""},
            "contrato": {"id": contrato_id, "nombre": contrato_id},
            "requerimiento": {"id": REQUERIMIENTO_ID, "nombre": "INE"}, "limitante": True,
            "sujeto": {"tipo": "Persona", "empresa": {"id": contratista_id, "nombre": ""},
                       "empleado": {"id": empleado_id, "nombre": ""}},
            # Vence antes de hoy_fijo: sin documento sale "Por subir" (no "En plazo").
            "periodo": {"clave": "unico", "inicio": "2026-01-01", "fin": "2026-12-31", "vence": "2026-01-01"}}


def ine(acc, doc_id, contratista_id, empleado_id, decision="Aprobado"):
    from lkf_addons.accesos.contratistas_contratos import opt

    f = acc.ctr_f["documentos_de_cumplimiento"]
    return {"_id": doc_id, "answers": {
        f["requerimiento_id"]: REQUERIMIENTO_ID, f["dueno_empresa_id"]: contratista_id,
        f["dueno_tipo"]: opt("Persona"), f["dueno_empleado_id"]: empleado_id,
        f["compartido_con"]: [{f["compartido_con_id"]: CLIENTE}],
        f["aprobaciones"]: [{f["aprobacion_cliente_id"]: CLIENTE, f["aprobacion_decision"]: opt(decision)}],
        # Se subió desde un solo contrato. A propósito: si el motor llegara a
        # filtrar por contrato, el test truena en c-a2. No agregar los demás.
        f["contratos"]: [{f["contratos_id"]: "c-a1"}],
    }}


@pytest.mark.unit
@pytest.mark.target("_cum_estado")
def test_un_documento_del_empleado_cubre_todos_sus_contratos(accesos_no_api, mocker):
    """
    2612-1870: el cliente tiene 3 contratos con el contratista A y 2 con el
    contratista B, todos con el requerimiento INE. El INE del empleado de A
    se sube una vez (desde un solo contrato) y cubre sus 3 filas; el empleado
    de B tiene su propio INE y cubre sus 2. El INE de uno no cubre al otro.
    Si falla, el contratista tiene que subir el mismo INE en cada contrato.
    """
    acc = accesos_no_api
    hoy_fijo(acc, mocker)  # 2026-06-15
    doc_a, doc_b = ine(acc, "ine-a", CONTRATISTA, EMPLEADO_A), ine(acc, "ine-b", CONTRATISTA_B, EMPLEADO_B)
    cache = {f"docs:{CONTRATISTA}": [doc_a], f"docs:{CONTRATISTA_B}": [doc_b]}

    for contrato_id in ("c-a1", "c-a2", "c-a3"):
        estado, doc = acc._cum_estado(fila_ine(contrato_id, CONTRATISTA, EMPLEADO_A), CLIENTE, cache)
        assert (estado, doc and doc["_id"]) == ("Cumplido", "ine-a"), f"El INE del empleado A no cubrió {contrato_id}"
    for contrato_id in ("c-b1", "c-b2"):
        estado, doc = acc._cum_estado(fila_ine(contrato_id, CONTRATISTA_B, EMPLEADO_B), CLIENTE, cache)
        assert (estado, doc and doc["_id"]) == ("Cumplido", "ine-b"), f"El INE del empleado B no cubrió {contrato_id}"

    # Otro empleado de A, sin INE: no toma el del empleado A.
    estado, doc = acc._cum_estado(fila_ine("c-a1", CONTRATISTA, "6900000000000000000000e6"), CLIENTE, cache)
    assert (estado, doc) == ("Por subir", None)
    # MX-02: para otro cliente con quien no se compartió, no cuenta.
    estado, doc = acc._cum_estado(fila_ine("c-a1", CONTRATISTA, EMPLEADO_A), OTRO_CLIENTE, cache)
    assert (estado, doc) == ("Por subir", None)


@pytest.mark.unit
@pytest.mark.target("_cum_estado")
def test_rechazar_el_documento_del_empleado_lo_rechaza_en_todos_sus_contratos(accesos_no_api, mocker):
    """
    2612-1870: el INE es uno solo, así que su decisión vale en todos los
    contratos del empleado: rechazado, sale Rechazado en los 3. Si falla, un
    contrato sigue Cumplido con un INE que el cliente ya rechazó.
    """
    acc = accesos_no_api
    hoy_fijo(acc, mocker)
    cache = {f"docs:{CONTRATISTA}": [ine(acc, "ine-a", CONTRATISTA, EMPLEADO_A, "Rechazado")]}

    estados = {acc._cum_estado(fila_ine(c, CONTRATISTA, EMPLEADO_A), CLIENTE, cache)[0] for c in ("c-a1", "c-a2", "c-a3")}
    assert estados == {"Rechazado"}


@pytest.mark.unit
@pytest.mark.target("_cum_filas_contrato")
def test_ligar_al_empleado_a_tres_contratos_le_pide_un_solo_ine(accesos_no_api, mocker):
    """
    2612-1870 de punta a punta: el empleado ligado a 3 contratos del mismo
    cliente genera su fila INE en cada uno, y un solo INE aprobado las deja
    Cumplido. Si falla, al ligarlo a un contrato más no se le pide el INE o
    hay que volver a subirlo.
    """
    acc = accesos_no_api
    hoy_fijo(acc, mocker)  # 2026-06-15
    fc = acc.ctr_f["contratos_de_servicio"]
    cache = {
        f"rec:{SERVICIO_ID}": [REQUERIMIENTO_ID],
        f"req:{REQUERIMIENTO_ID}": {**REQ_VIGENCIA, "id": REQUERIMIENTO_ID, "nombre": "INE",
                                    "ambito": "Persona", "limitante": True},
        f"docs:{CONTRATISTA}": [ine(acc, "ine-a", CONTRATISTA, EMPLEADO_A)],
    }

    filas = []
    for cid in ("c-a1", "c-a2", "c-a3"):
        rec = contrato(acc, "2026-01-01", "2026-12-31")
        rec["_id"] = cid
        rec["answers"][fc["empleados"]] = [{fc["empleado_id"]: EMPLEADO_A, fc["empleado"]: "Paco Soto"}]
        filas += acc._cum_filas_contrato(rec, cache)

    assert sorted(fl["contrato"]["id"] for fl in filas) == ["c-a1", "c-a2", "c-a3"]
    resultados = [acc._cum_estado(fl, CLIENTE, cache) for fl in filas]
    assert {(estado, doc and doc["_id"]) for estado, doc in resultados} == {("Cumplido", "ine-a")}


@pytest.mark.unit
@pytest.mark.target("recalcular_contrato")
def test_el_recalculo_no_quita_a_quien_ligaron_mientras_calculaba(accesos_no_api, mocker):
    """
    Calcular toma segundos y al guardar se reemplaza el contrato completo. Si
    se guarda con lo leído al inicio, la persona ligada en ese rato desaparece.
    """
    acc = accesos_no_api
    fc = acc.ctr_f["contratos_de_servicio"]
    ana, beto = {fc["empleado_id"]: "ana"}, {fc["empleado_id"]: "beto"}
    base = {fc["folio"]: "C-0099", fc["cliente_id"]: CLIENTE, fc["cumplimiento_pct"]: 100}
    acc.CUMPLIMIENTO_FORM = 1
    lecturas = [{"_id": "c1", "answers": {**base, fc["empleados"]: [ana]}},
                {"_id": "c1", "answers": {**base, fc["empleados"]: [ana, beto]}}]
    mocker.patch.object(acc, "_ctr_get", side_effect=lecturas)
    mocker.patch.object(acc, "_ctr_find", return_value=[])
    mocker.patch.object(acc, "sync_es_espejo", return_value=False)
    mocker.patch.object(acc, "_cum_con_anteriores", return_value=[])
    mocker.patch.object(acc, "_cum_sincronizar", return_value={})
    mocker.patch.object(acc, "ctr_calcular_estatus", return_value="Activo")
    mocker.patch.object(acc, "_ctr_evento")
    mocker.patch.object(acc, "sync_cumplimiento_seguro")
    patch = mocker.patch.object(acc, "_ctr_patch")
    acc.recalcular_contrato("c1")
    assert patch.call_args.args[2][fc["empleados"]] == [ana, beto]
