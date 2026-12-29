# coding: utf-8

"""Contratistas: un documento nuevo sin aprobar no baja lo que ya estaba aprobado.

Back: contratistas_cumplimiento.py (_cum_estado), contratistas_documentos.py
(_doc_previa, upload_documento, review_documento, aprobar_documento_ia) y
contratistas_sync.py. Antes, volver a subir un documento aprobado bajaba los
contratos y detenía a la persona en la caseta hasta que alguien lo revisara. Se
corren a mano (no están en test_unit_cases.py). HOY es 2026-06-15.
"""

import pytest

from ..data.contratistas_data import CLIENTE, CONTRATISTA, OTRO_CLIENTE
from .ayudas_documentos import BUENA, DOC, REL, _doc_pendiente, documento_sync, opt, recibir
from .test_unit_cases import documento, fila_empresa, hoy_fijo, mensaje

pytestmark = pytest.mark.back("sanic")

UNICO = {"clave": "unico", "inicio": "2026-01-01", "fin": "2026-12-31", "vence": "2026-01-01"}


def fila(acc, mocker, *docs, periodo=None):
    """(estado, id del documento) de la fila de CLIENTE. `docs`: del más nuevo al más viejo."""
    hoy_fijo(acc, mocker)
    docs = [{**d, "_id": f"doc{i}"} for i, d in enumerate(docs)]
    estado, doc = acc._cum_estado(fila_empresa(periodo or UNICO), CLIENTE, {f"docs:{CONTRATISTA}": docs})
    return estado, doc and doc["_id"]


def uno(acc, decision, vigencia_fin=None, previa=None, vence=None):
    """Documento con la decisión de CLIENTE y, si trae `previa`, la versión que ya había aprobado."""
    f = acc.ctr_f["documentos_de_cumplimiento"]
    d = documento(acc, [CLIENTE], {CLIENTE: decision}, vigencia_fin)
    if previa:
        d["answers"][f["aprobaciones"]][0].update({f["aprobacion_previa_version"]: previa, f["aprobacion_previa_vence"]: vence})
    return d


# ------------------------------------------------- documento aparte


@pytest.mark.unit
@pytest.mark.target("_cum_estado")
def test_un_documento_nuevo_por_revisar_no_quita_el_aprobado(accesos_no_api, mocker):
    """Prueba real del 2026-12-24: 9 contratos bajaron de 100 a 50 %. La fila sigue
    cumpliendo y trae el nuevo, para que el cliente lo pueda revisar."""
    acc = accesos_no_api
    assert fila(acc, mocker, uno(acc, "pendiente"), uno(acc, "aprobado", "2026-12-31")) == ("Cumplido", "doc0")


@pytest.mark.unit
@pytest.mark.target("_cum_estado")
def test_un_documento_nuevo_rechazado_no_quita_el_aprobado(accesos_no_api, mocker):
    """Subir un archivo equivocado no invalida el bueno."""
    acc = accesos_no_api
    assert fila(acc, mocker, uno(acc, "rechazado"), uno(acc, "aprobado")) == ("Cumplido", "doc0")


@pytest.mark.unit
@pytest.mark.target("_cum_estado")
def test_si_el_aprobado_ya_vencio_la_fila_dice_como_va_el_nuevo(accesos_no_api, mocker):
    """Lo vencido no cubre a nadie."""
    acc = accesos_no_api
    assert fila(acc, mocker, uno(acc, "pendiente"), uno(acc, "aprobado", "2026-06-14")) == ("Por revisar", "doc0")


@pytest.mark.unit
@pytest.mark.target("_cum_estado")
def test_un_documento_nuevo_aprobado_y_vencido_gana_al_anterior(accesos_no_api, mocker):
    """El cliente ya aprobó el nuevo: es el que cuenta, aunque venza antes."""
    acc = accesos_no_api
    assert fila(acc, mocker, uno(acc, "aprobado", "2026-06-14"), uno(acc, "aprobado"))[0] == "Vencido"


@pytest.mark.unit
@pytest.mark.target("_cum_estado")
def test_lo_que_aprobo_otro_cliente_no_cubre_a_este(accesos_no_api, mocker):
    """Cada cliente decide lo suyo, también con el documento anterior."""
    acc = accesos_no_api
    viejo = documento(acc, [CLIENTE, OTRO_CLIENTE], {OTRO_CLIENTE: "aprobado", CLIENTE: "rechazado"})
    assert fila(acc, mocker, uno(acc, "pendiente"), viejo)[0] == "Por revisar"


# ------------------------------------------------- versión nueva


@pytest.mark.unit
@pytest.mark.target("_cum_estado")
def test_una_version_nueva_por_revisar_no_quita_la_aprobada(accesos_no_api, mocker):
    """El botón Reemplazar: el mismo documento con la versión 1 aprobada."""
    acc = accesos_no_api
    assert fila(acc, mocker, uno(acc, "pendiente", previa=1, vence="2026-12-31"))[0] == "Cumplido"


@pytest.mark.unit
@pytest.mark.target("_cum_estado")
def test_la_version_aprobada_deja_de_contar_cuando_vence(accesos_no_api, mocker):
    """Si falla, alguien entra a la caseta con un documento vencido. La vigencia que
    declara la versión nueva no cuenta: nadie la ha aprobado."""
    acc = accesos_no_api
    assert fila(acc, mocker, uno(acc, "pendiente", "2030-01-01", previa=1, vence="2026-06-14"))[0] == "Por revisar"


@pytest.mark.unit
@pytest.mark.target("_cum_estado")
def test_reemplazar_un_documento_vencido_no_revive_uno_mas_viejo(accesos_no_api, mocker):
    """Si falla, el contratista entra a la caseta subiendo cualquier archivo encima del vencido."""
    acc = accesos_no_api
    viejo = uno(acc, "aprobado")
    assert fila(acc, mocker, uno(acc, "pendiente", previa=1, vence="2026-06-14"), viejo)[0] == "Por revisar"
    assert fila(acc, mocker, uno(acc, "rechazado", previa=1, vence="2026-06-14"), viejo)[0] == "Rechazado"


@pytest.mark.unit
@pytest.mark.target("_cum_estado")
def test_lo_de_un_anio_anterior_se_juzga_al_cierre_de_ese_anio(accesos_no_api, mocker):
    """Igual que con lo aprobado: que venza después no deja pendiente lo ya cumplido."""
    acc = accesos_no_api
    periodo = {**UNICO, "inicio": "2025-01-01", "fin": "2025-12-31"}
    assert fila(acc, mocker, uno(acc, "pendiente", previa=1, vence="2026-01-31"), periodo=periodo)[0] == "Cumplido"


# ------------------------------------------------- qué se guarda


def reemplazar(acc, mocker, doc, **extra):
    """La aprobación de CLIENTE después de subir una versión nueva de `doc`."""
    f = acc.ctr_f["documentos_de_cumplimiento"]
    doc["answers"].update({f["dueno_empresa_id"]: CONTRATISTA, f["versiones"]: [{}, {}]})
    hoy_fijo(acc, mocker)
    for nombre, valor in (("_doc_requiere_forma", None), ("ctr_empresa_activa_id", CONTRATISTA), ("_doc_visible", doc),
                          ("_doc_version", {}), ("_doc_recalcular", None), ("get_documento", {}),
                          ("_sync_en_fondo", None), ("get_umbral_ia", {"umbral": None})):
        mocker.patch.object(acc, nombre, return_value=valor)
    patch = mocker.patch.object(acc, "_ctr_patch")
    acc.upload_documento({"archivo": {"name": "v3.pdf", "file_url": "https://x/v3.pdf"}, "reemplaza_id": "doc", **extra})
    return previa_de(acc, patch.call_args[0][2])


def previa_de(acc, answers):
    """(decisión, versión aprobada antes, su vencimiento) de la primera aprobación."""
    f = acc.ctr_f["documentos_de_cumplimiento"]
    x = answers[f["aprobaciones"]][0]
    return x[f["aprobacion_decision"]], x.get(f["aprobacion_previa_version"]), x.get(f["aprobacion_previa_vence"])


@pytest.mark.unit
@pytest.mark.target("upload_documento", "_doc_previa")
def test_al_reemplazar_se_guarda_que_version_estaba_aprobada(accesos_no_api, mocker):
    """Reemplazar borra la decisión y la vigencia: aquí queda lo que valía."""
    acc = accesos_no_api
    assert reemplazar(acc, mocker, uno(acc, "aprobado", "2026-12-31")) == ("pendiente", 2, "2026-12-31")


@pytest.mark.unit
@pytest.mark.target("upload_documento", "_doc_previa")
def test_al_reemplazar_otra_vez_se_conserva_la_ultima_aprobada(accesos_no_api, mocker):
    """Dos versiones seguidas sin aprobar: sigue valiendo la 1."""
    acc = accesos_no_api
    assert reemplazar(acc, mocker, uno(acc, "rechazado", "2030-01-01", previa=1, vence="2026-12-31")) == (
        "pendiente", 1, "2026-12-31")


@pytest.mark.unit
@pytest.mark.target("upload_documento", "_doc_cambio_destino")
def test_ponerle_periodo_al_reemplazar_no_arrastra_lo_aprobado(accesos_no_api, mocker):
    """Se aprobó sin periodo: no cubre el mes que diga el contratista."""
    acc = accesos_no_api
    mes = {"clave": "2026-05", "inicio": "2026-05-01", "fin": "2026-05-31"}
    assert reemplazar(acc, mocker, uno(acc, "aprobado"), periodo=mes) == ("pendiente", None, None)


def revisar(acc, mocker, decision):
    """La aprobación después de que una persona decide la versión 2, con la 1 aprobada antes."""
    f = acc.ctr_f["documentos_de_cumplimiento"]
    doc = uno(acc, "pendiente", previa=1, vence="2026-12-31")
    doc["answers"][f["versiones"]] = [{}, {}]
    hoy_fijo(acc, mocker)
    for nombre, valor in (("_doc_requiere_forma", None), ("ctr_empresa_activa_id", CLIENTE), ("_doc_visible", doc),
                          ("_ctr_autor", "revisor"), ("_doc_decidido", None), ("get_documento", {})):
        mocker.patch.object(acc, nombre, return_value=valor)
    patch = mocker.patch.object(acc, "_ctr_patch")
    acc.review_documento("doc", decision, "motivo")
    return previa_de(acc, patch.call_args[0][2])


@pytest.mark.unit
@pytest.mark.target("review_documento")
def test_rechazar_la_version_nueva_conserva_la_aprobada(accesos_no_api, mocker):
    """El contrato no baja por rechazar un archivo equivocado."""
    assert revisar(accesos_no_api, mocker, "Rechazado") == ("rechazado", 1, "2026-12-31")


@pytest.mark.unit
@pytest.mark.target("review_documento")
def test_aprobar_la_version_nueva_olvida_la_anterior(accesos_no_api, mocker):
    """Si después el cliente se arrepiente y la rechaza, la vieja no revive."""
    assert revisar(accesos_no_api, mocker, "Aprobado") == ("aprobado", None, None)


@pytest.mark.unit
@pytest.mark.target("delete_documento")
def test_no_se_borra_un_documento_con_una_version_ya_aprobada(accesos_no_api, mocker):
    """Borrarlo quitaría lo aprobado y bajaría el contrato."""
    acc = accesos_no_api
    doc = uno(acc, "pendiente", previa=1)
    doc["answers"][acc.ctr_f["documentos_de_cumplimiento"]["dueno_empresa_id"]] = CONTRATISTA
    for nombre, valor in (("_doc_requiere_forma", None), ("ctr_empresa_activa_id", CONTRATISTA), ("_doc_visible", doc)):
        mocker.patch.object(acc, nombre, return_value=valor)
    api = mocker.patch.object(acc, "lkf_api")
    with pytest.raises(Exception) as exc:
        acc.delete_documento("doc")
    assert "ya aprob" in mensaje(exc)
    api.patch_record_list.assert_not_called()


def decide_la_ia(acc, mocker, lectura):
    """La aprobación después de que la IA decide la versión 2, con la 1 aprobada antes."""
    f, rec = _doc_pendiente(acc)
    rec["answers"][f["aprobaciones"]][0].update({f["aprobacion_previa_version"]: 1, f["aprobacion_previa_vence"]: "2026-12-31"})
    mocker.patch.object(acc, "_ctr_get", return_value=rec)
    mocker.patch.object(acc, "analizar_documento", return_value=lectura)
    mocker.patch.object(acc, "_doc_decidido")
    patch = mocker.patch.object(acc, "_ctr_patch")
    acc.aprobar_documento_ia("d1")
    return previa_de(acc, patch.call_args[0][2])


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia")
def test_si_la_ia_rechaza_la_version_nueva_se_conserva_la_aprobada(cliente_con_umbral, mocker):
    """El caso más común: un archivo equivocado que la IA rechaza sola."""
    ilegible = {**BUENA, "legible": False}
    assert decide_la_ia(cliente_con_umbral, mocker, ilegible) == (opt("Rechazado"), 1, "2026-12-31")


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia")
def test_si_la_ia_aprueba_la_version_nueva_se_olvida_la_anterior(cliente_con_umbral, mocker):
    """Igual que cuando aprueba una persona."""
    assert decide_la_ia(cliente_con_umbral, mocker, BUENA) == (opt("Aprobado"), None, None)


def cambia_mientras_lee(acc, mocker, campo, valor):
    """Leer tarda hasta un minuto: la IA aprobaría algo que no estaba cuando empezó."""
    f, antes = _doc_pendiente(acc)
    _, despues = _doc_pendiente(acc)
    despues["answers"][f[campo]] = valor
    mocker.patch.object(acc, "_ctr_get", side_effect=[antes, despues])
    mocker.patch.object(acc, "analizar_documento", return_value=BUENA)
    mocker.patch.object(acc, "_doc_decidido")
    patch = mocker.patch.object(acc, "_ctr_patch")
    assert acc.aprobar_documento_ia("d1") is None
    patch.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia")
def test_la_ia_no_aprueba_si_la_vigencia_cambio_mientras_leia(cliente_con_umbral, mocker):
    """Quedaría aprobada una vigencia que nadie comparó."""
    cambia_mientras_lee(cliente_con_umbral, mocker, "vigencia_fin", "2030-12-31")


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia")
def test_la_ia_no_aprueba_si_el_empleado_cambio_mientras_leia(cliente_con_umbral, mocker):
    """El INE de un empleado quedaría aprobado para otro."""
    cambia_mientras_lee(cliente_con_umbral, mocker, "dueno_empleado_id", "emp2")


# ------------------------------------------------- entre cuentas


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento")
def test_la_version_que_llega_de_la_otra_cuenta_conserva_lo_aprobado_aqui(cuenta_sync):
    """La vigencia es la que tenía este cliente, no la que trae la versión nueva."""
    cuenta_sync.doc = documento_sync(cuenta_sync, "Aprobado", versiones=1, vigencia_fin="2026-12-31")
    recibir(cuenta_sync, documento_sync(cuenta_sync, "Aprobado", versiones=2, vigencia_fin="2030-01-01"))
    assert previa_de(cuenta_sync.acc, cuenta_sync.guardado) == (opt("Pendiente"), 1, "2026-12-31")


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento")
def test_el_contratista_no_puede_mandar_una_aprobacion_previa(cuenta_sync):
    """Si falla, un contratista entra a la caseta diciendo que ya lo habían aprobado."""
    f = cuenta_sync.f
    llega = documento_sync(cuenta_sync, "Pendiente", versiones=2)
    llega[f["aprobaciones"]][0].update({f["aprobacion_previa_version"]: 1, f["aprobacion_previa_vence"]: "2030-01-01"})
    cuenta_sync.doc = documento_sync(cuenta_sync, "Rechazado", versiones=1)
    recibir(cuenta_sync, llega)
    assert previa_de(cuenta_sync.acc, cuenta_sync.guardado) == (opt("Pendiente"), None, None)


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento")
def test_si_cambia_de_requerimiento_lo_aprobado_ya_no_cuenta(cuenta_sync):
    """Se aprobó para otra cosa."""
    cuenta_sync.doc = documento_sync(cuenta_sync, "Aprobado", versiones=1, requerimiento_id="ine")
    recibir(cuenta_sync, documento_sync(cuenta_sync, "Aprobado", versiones=2, requerimiento_id="licencia"))
    assert previa_de(cuenta_sync.acc, cuenta_sync.guardado) == (opt("Pendiente"), None, None)


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento", "_doc_cambio_destino")
def test_lo_aprobado_no_pasa_a_otro_periodo(cuenta_sync):
    """Con versión nueva o con la misma: se aprobó mayo, no junio."""
    cuenta_sync.doc = documento_sync(cuenta_sync, "Aprobado", versiones=1, periodo_clave="2026-05")
    for versiones in (1, 2):
        recibir(cuenta_sync, documento_sync(cuenta_sync, "Aprobado", versiones=versiones, periodo_clave="2026-06"))
        assert previa_de(cuenta_sync.acc, cuenta_sync.guardado) == (opt("Pendiente"), None, None)


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento", "_doc_cambio_destino")
def test_lo_aprobado_no_pasa_a_otro_empleado(cuenta_sync):
    """Si falla, una persona entra a la caseta con el documento de otra."""
    persona = {"dueno_tipo": opt("Persona")}
    cuenta_sync.doc = documento_sync(cuenta_sync, "Aprobado", versiones=1, dueno_empleado_id="juan", **persona)
    recibir(cuenta_sync, documento_sync(cuenta_sync, "Aprobado", versiones=2, dueno_empleado_id="luis", **persona))
    assert previa_de(cuenta_sync.acc, cuenta_sync.guardado) == (opt("Pendiente"), None, None)


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento", "_doc_cambio_destino")
def test_reenviar_sin_cambios_no_quita_la_aprobacion(cuenta_sync):
    """El cuadre diario reenvía documentos: si falla, todo lo aprobado regresa a Por revisar."""
    igual = {"dueno_tipo": opt("Persona"), "dueno_empleado_id": "juan", "periodo_clave": "2026-05", "requerimiento_id": "ine"}
    cuenta_sync.doc = documento_sync(cuenta_sync, "Aprobado", **igual)
    recibir(cuenta_sync, documento_sync(cuenta_sync, "Pendiente", **igual))
    assert previa_de(cuenta_sync.acc, cuenta_sync.guardado)[0] == opt("Aprobado")


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento")
def test_la_otra_cuenta_no_borra_un_documento_con_una_version_aprobada(cuenta_sync):
    """El cliente se quedaría sin lo que aprobó y el contrato bajaría."""
    f = cuenta_sync.f
    cuenta_sync.doc = documento_sync(cuenta_sync, "Pendiente", versiones=2)
    cuenta_sync.doc[f["aprobaciones"]][0][f["aprobacion_previa_version"]] = 1
    with pytest.raises(Exception) as exc:
        cuenta_sync.acc._sync_in_documento(cuenta_sync.acc, REL, {"documento_id": DOC, "borrar": True})
    assert "no se puede borrar" in mensaje(exc)


@pytest.mark.unit
@pytest.mark.target("_sync_in_decision_documento")
def test_el_rechazo_que_regresa_conserva_lo_aprobado_del_contratista(cuenta_sync):
    """La cuenta del contratista guarda lo mismo que la del cliente."""
    f = cuenta_sync.f
    cuenta_sync.doc = documento_sync(cuenta_sync, "Pendiente", versiones=2)
    cuenta_sync.doc[f["aprobaciones"]][0].update({f["aprobacion_previa_version"]: 1, f["aprobacion_previa_vence"]: "2026-12-31"})
    cuenta_sync.acc._sync_in_decision_documento(cuenta_sync.acc, REL, {
        "documento_id": DOC, "version": 2, "aprobacion": {f["aprobacion_decision"]: opt("Rechazado")}})
    assert previa_de(cuenta_sync.acc, cuenta_sync.guardado) == (opt("Rechazado"), 1, "2026-12-31")
