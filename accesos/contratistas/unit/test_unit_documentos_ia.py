# coding: utf-8

"""Contratistas: la IA decide sola los documentos de contratistas cuando su
lectura llega al umbral que configuró el cliente (2612-1867; rechazo con
motivo y criterios del requerimiento: junta 12-18). Back:
contratistas_documentos.py (doc_auto_decision, get/set_umbral_ia,
aprobar_documento_ia, review_documento), contratistas_documentos_ia.py
(criterios en analizar_documento) y contratistas_sync.py
(_sync_in_documento lo encola).

Regla: la cuenta del cliente relee el archivo con su IA (la lectura que manda
el contratista no cuenta). Con umbral (70-95) aprueba, rechaza con motivo
cuando está segura (ilegible, otro requerimiento u otro dueño, vencido o un
criterio que no se cumple) o deja Pendiente con el motivo para el revisor.
Sin umbral nada cambia. Una persona puede cambiar después lo que decidió la IA.
"""

import threading

import pytest

from .ayudas_documentos import BUENA, REQ, _doc_pendiente, opt
from .test_unit_cases import hoy_fijo, mensaje

pytestmark = pytest.mark.back("sanic")

HOY = "2026-06-15"


def decidir(umbral=70, capturada=BUENA["campos"]["vigencia_fin"], en_ceros=False, vence=False, calculada="", **cambio):
    """
    Pato (juntas 12-16 y 12-18): la IA aprueba sola y, si el documento no es
    el que se pide, rechaza y le dice al contratista por qué ("no viene la
    edad"), sin que nadie lo revise. Solo rechaza cuando está segura
    (confianza >= umbral): ilegible, otro requerimiento u otro dueño con
    certeza, vencido o un criterio del requerimiento que no se cumple. Lo
    dudoso (confianza baja, RFC distinto, criterio sin respuesta) queda
    Pendiente con su motivo para el revisor. Sin umbral no decide nada.
    Si falla, entran documentos que no son el que se pide, o la IA rechaza
    sin estar segura y el contratista no sabe qué corregir.

    Regresa (decisión, motivo) de la lectura BUENA (confianza 88) con `cambio`. `capturada` y
    `en_ceros` son lo que capturó el contratista.
    """
    from lkf_addons.accesos.contratistas_documentos import doc_auto_decision

    return doc_auto_decision({**BUENA, **cambio}, umbral, HOY, capturada, requerimiento_id=REQ, propietario_id="emp1",
                             en_ceros=en_ceros, vence=vence, calculada=calculada)


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_la_ia_aprueba_si_su_confianza_pasa_el_umbral():
    """Aprueba sin motivo."""
    assert decidir(85) == ("Aprobado", "")


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_la_ia_aprueba_si_su_confianza_es_igual_al_umbral():
    """El umbral es inclusivo."""
    assert decidir(88) == ("Aprobado", "")


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_la_ia_deja_pendiente_si_su_confianza_no_llega_al_umbral():
    """El motivo dice que fue por la confianza."""
    decision, motivo = decidir(90)
    assert decision == "Pendiente" and "Confianza" in motivo


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_la_ia_no_decide_nada_sin_umbral():
    """La cuenta no prendió la revisión automática."""
    assert decidir(None) == (None, "")


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_la_ia_rechaza_un_documento_ilegible():
    """El contratista sabe que no se pudo leer."""
    decision, motivo = decidir(legible=False)
    assert decision == "Rechazado" and "No se pudo leer" in motivo


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_la_ia_deja_pendiente_si_la_confianza_no_es_un_numero():
    """El modelo a veces contesta texto: cuenta como confianza baja."""
    decision, motivo = decidir(confianza="no es número")
    assert decision == "Pendiente" and "Confianza" in motivo


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_la_ia_deja_pendiente_si_hay_una_alerta_de_error():
    """Un RFC distinto lo ve el revisor."""
    decision, motivo = decidir(alertas=[{"nivel": "error", "titulo": "El RFC no coincide"}])
    assert decision == "Pendiente" and "El RFC no coincide" in motivo


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_la_ia_aprueba_aunque_haya_un_aviso():
    """Un aviso no detiene la aprobación."""
    assert decidir(alertas=[{"nivel": "aviso", "titulo": "Ya hay un documento"}]) == ("Aprobado", "")


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_la_ia_rechaza_un_documento_vencido():
    """El motivo trae la fecha en que venció."""
    decision, motivo = decidir(campos={"vigencia_fin": "2026-06-14"})
    assert decision == "Rechazado" and "venció el 2026-06-14" in motivo


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_queda_pendiente_si_la_vigencia_capturada_no_es_la_del_archivo():
    """La caseta cuenta la capturada: si se aprobara, entraría con un documento vencido. El motivo trae las dos."""
    decision, motivo = decidir(capturada="2030-12-31")
    assert decision == "Pendiente" and "2030-12-31" in motivo and "2027-01-31" in motivo


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_queda_pendiente_si_no_se_capturo_la_vigencia_que_trae_el_archivo():
    """Sin vigencia capturada el documento nunca vencería."""
    assert decidir(capturada="")[0] == "Pendiente"


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_queda_pendiente_si_la_vigencia_capturada_no_se_lee_en_el_archivo():
    """Nadie la confirmó."""
    assert decidir(campos={})[0] == "Pendiente"


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_la_ia_aprueba_un_documento_sin_vigencia():
    """No se capturó ni la trae: coinciden."""
    assert decidir(capturada=None, campos={}) == ("Aprobado", "")


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_queda_pendiente_si_se_capturo_en_ceros_y_el_archivo_no_lo_dice():
    """En ceros también cumple el requerimiento."""
    decision, motivo = decidir(en_ceros=True)
    assert decision == "Pendiente" and "en ceros" in motivo


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_la_ia_aprueba_en_ceros_si_el_archivo_lo_dice():
    """Lo capturado y lo leído coinciden."""
    assert decidir(en_ceros=True, campos={**BUENA["campos"], "en_ceros": True}) == ("Aprobado", "")


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_con_una_alerta_tambien_se_avisa_que_la_vigencia_no_coincide():
    """Si solo viera la alerta, el revisor aprobaría sin saber que la fecha es otra."""
    decision, motivo = decidir(capturada="2030-12-31", alertas=[{"nivel": "error", "titulo": "El RFC no coincide"}])
    assert decision == "Pendiente" and "RFC" in motivo and "2030-12-31" in motivo


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia")
def test_si_la_ia_aprueba_la_version_pierde_su_motivo_de_rechazo(cliente_con_umbral, mocker):
    """Saldría aceptada y con motivo de rechazo a la vez."""
    acc = cliente_con_umbral
    f, rec = _doc_pendiente(acc)
    rec["answers"][f["versiones"]][0][f["version_motivo_rechazo"]] = "Borroso"
    mocker.patch.object(acc, "_ctr_get", return_value=rec)
    mocker.patch.object(acc, "analizar_documento", return_value=BUENA)
    mocker.patch.object(acc, "_doc_decidido")
    patch = mocker.patch.object(acc, "_ctr_patch")
    assert acc.aprobar_documento_ia("d1") == "Aprobado"
    assert f["version_motivo_rechazo"] not in patch.call_args[0][2][f["versiones"]][0]


def decidir_acuse(acc, mocker, vence, vigencia=(30, "días"), emision="2026-06-10", **lectura):
    """
    Un acuse solo trae su emisión: el vencimiento lo calcula el sistema con la vigencia del
    requerimiento. Se compara contra ese cálculo y no solo contra la emisión, porque con la
    emisión buena y un vencimiento inventado la caseta dejaría entrar años. `vence` es lo
    registrado y `vigencia` la del requerimiento en la cuenta del cliente.
    """
    f, rec = _doc_pendiente(acc)
    fr = acc.ctr_f["requerimientos_de_cumplimiento"]
    rec["answers"][f["vigencia_fin"]] = vence
    n, unidad = vigencia
    req = {"_id": REQ, "answers": {fr["vigencia_n"]: n, fr["vigencia_unidad"]: opt(unidad)}}
    mocker.patch.object(acc, "REQUERIMIENTOS_FORM", 77, create=True)
    mocker.patch.object(acc, "_ctr_get", side_effect=lambda form, _id: req if form == 77 else rec)
    mocker.patch.object(acc, "analizar_documento", return_value={**BUENA, "campos": {"vigencia_inicio": emision}, **lectura})
    mocker.patch.object(acc, "_doc_decidido")
    mocker.patch.object(acc, "_ctr_patch")
    return acc.aprobar_documento_ia("d1")


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia", "vence_por_emision")
def test_la_ia_aprueba_un_acuse_que_vence_segun_su_emision(cliente_con_umbral, mocker):
    """10 de junio + 30 días. Si falla, todos los acuses los revisa una persona."""
    assert decidir_acuse(cliente_con_umbral, mocker, "2026-07-10") == "Aprobado"


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia", "vence_por_emision")
def test_queda_pendiente_un_acuse_con_un_vencimiento_inventado(cliente_con_umbral, mocker):
    """La emisión es buena, el vencimiento no."""
    assert decidir_acuse(cliente_con_umbral, mocker, "2030-12-31") == "Pendiente"


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia", "vence_por_emision")
def test_queda_pendiente_un_acuse_con_otra_fecha_de_emision(cliente_con_umbral, mocker):
    """El contratista puso el 14 de junio y el archivo dice el 10."""
    assert decidir_acuse(cliente_con_umbral, mocker, "2026-07-14") == "Pendiente"


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia", "vence_por_emision")
def test_queda_pendiente_un_acuse_si_el_requerimiento_no_tiene_vigencia(cliente_con_umbral, mocker):
    """No hay con qué calcular cuándo vence."""
    assert decidir_acuse(cliente_con_umbral, mocker, "2026-07-10", vigencia=(None, "días")) == "Pendiente"


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia", "vence_por_emision")
def test_queda_pendiente_un_acuse_si_no_se_lee_su_emision(cliente_con_umbral, mocker):
    """El archivo no trae ninguna fecha."""
    assert decidir_acuse(cliente_con_umbral, mocker, "2026-07-10", emision=None) == "Pendiente"


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia")
def test_no_se_calcula_si_el_archivo_trae_un_vencimiento_que_no_se_entendio(cliente_con_umbral, mocker):
    """El calculado coincide, pero el archivo dice otra fecha."""
    assert decidir_acuse(cliente_con_umbral, mocker, "2026-07-10", trae_vencimiento=True) == "Pendiente"


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia")
def test_queda_pendiente_si_no_se_registro_el_vencimiento_y_el_requerimiento_lo_pide(cliente_con_umbral, mocker):
    """Vacío nunca vencería: bastaría con no capturarlo."""
    assert decidir_acuse(cliente_con_umbral, mocker, "") == "Pendiente"


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia")
def test_queda_pendiente_si_el_requerimiento_pide_vigencia_y_no_se_lee_ninguna_fecha(cliente_con_umbral, mocker):
    """Si falla, basta no capturar el vencimiento y subir un archivo donde no se lea: queda aprobado para siempre."""
    assert decidir_acuse(cliente_con_umbral, mocker, "", emision=None) == "Pendiente"


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_el_motivo_dice_que_el_requerimiento_pide_vigencia():
    """Sin eso el revisor no sabe por qué le llegó: no hay dos fechas que comparar."""
    decision, motivo = decidir(capturada="", campos={}, vence=True)
    assert decision == "Pendiente" and "requerimiento pide vigencia" in motivo


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia")
def test_la_ia_aprueba_un_permanente_sin_ninguna_fecha(cliente_con_umbral, mocker):
    """El requerimiento sin vigencia no vence: no tiene por qué traer fecha."""
    assert decidir_acuse(cliente_con_umbral, mocker, "", vigencia=(None, "días"), emision=None) == "Aprobado"


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia")
def test_la_ia_aprueba_sin_vencimiento_si_el_requerimiento_no_lo_pide(cliente_con_umbral, mocker):
    """Hay documentos que no vencen."""
    assert decidir_acuse(cliente_con_umbral, mocker, "", vigencia=(None, "días")) == "Aprobado"


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_queda_pendiente_si_no_se_registro_un_vencimiento_que_no_se_entendio():
    """El archivo sí trae uno: no es un documento que no vence."""
    assert decidir(capturada="", campos={}, trae_vencimiento=True)[0] == "Pendiente"


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_no_se_rechaza_por_un_vencimiento_registrado_que_no_es_el_de_su_emision():
    """El contratista registró mal el año; por la emisión sigue vigente. Lo ve una persona."""
    assert decidir(capturada="2025-07-10", campos={"vigencia_inicio": "2026-06-10"}, calculada="2026-07-10")[0] == "Pendiente"


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_se_rechaza_si_ya_vencio_con_la_registrada_y_por_su_emision():
    """Aunque no coincidan, con las dos está vencido."""
    assert decidir(capturada="2025-07-10", campos={"vigencia_inicio": "2025-07-11"}, calculada="2025-08-10")[0] == "Rechazado"


@pytest.mark.unit
@pytest.mark.target("vence_por_emision")
def test_el_vencimiento_por_emision_en_meses_cae_al_fin_de_mes():
    """31 de enero + 1 mes. Lo usan el acuse al subirse y la IA al revisarlo."""
    from datetime import date

    from lkf_addons.accesos.contratistas_documentos import vence_por_emision

    assert vence_por_emision(date(2026, 1, 31), {"n": 1, "unidad": "meses"}) == "2026-02-28"


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_la_ia_rechaza_un_vencido_aunque_se_capture_otra_vigencia():
    """El archivo manda: el rechazo no se vuelve Pendiente."""
    assert decidir(capturada="2030-12-31", campos={"vigencia_fin": "2026-06-14"})[0] == "Rechazado"


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia")
def test_la_ia_compara_con_lo_que_esta_guardado_en_el_documento(cliente_con_umbral, mocker):
    """Vigencia y en ceros salen del registro. El revisor ve los dos motivos."""
    acc = cliente_con_umbral
    f, rec = _doc_pendiente(acc)
    rec["answers"].update({f["vigencia_fin"]: "2030-12-31", f["en_ceros"]: opt("Sí")})
    mocker.patch.object(acc, "_ctr_get", return_value=rec)
    mocker.patch.object(acc, "analizar_documento", return_value=BUENA)
    patch = mocker.patch.object(acc, "_ctr_patch")
    assert acc.aprobar_documento_ia("d1") == "Pendiente"
    motivo = patch.call_args[0][2][f["aprobaciones"]][0][f["aprobacion_motivo"]]
    assert "2030-12-31" in motivo and "en ceros" in motivo


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_la_ia_rechaza_si_esta_segura_de_que_es_otro_requerimiento():
    """Confianza 90 en que es otro."""
    decision, motivo = decidir(mapeo={"id": "otro", "confianza": 90})
    assert decision == "Rechazado" and "no corresponde al requerimiento" in motivo


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_la_ia_deja_pendiente_si_duda_de_que_sea_otro_requerimiento():
    """Confianza 60: no alcanza para rechazar."""
    decision, motivo = decidir(mapeo={"id": "otro", "confianza": 60})
    assert decision == "Pendiente" and "otro requerimiento" in motivo


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_la_ia_no_rechaza_si_el_requerimiento_esperado_no_iba_en_la_lista():
    """Inactivo o más de 200: la IA no podía elegirlo, aunque esté segura de otro."""
    decision, motivo = decidir(mapeo={"id": "otro", "confianza": 95}, esperado_en_lista=False)
    assert decision == "Pendiente" and "otro requerimiento" in motivo


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_la_ia_deja_pendiente_si_no_reconoce_el_requerimiento():
    """No eligió ninguno de la lista."""
    decision, motivo = decidir(mapeo={"id": None, "confianza": 0})
    assert decision == "Pendiente" and "No se reconoció qué requerimiento" in motivo


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_la_ia_rechaza_si_esta_segura_de_que_es_de_otra_persona():
    """Confianza 90 en que es de otro empleado."""
    decision, motivo = decidir(propietario={"id": "otro_empleado", "confianza": 90})
    assert decision == "Rechazado" and "otra persona" in motivo


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_la_ia_deja_pendiente_si_duda_de_que_sea_de_otra_persona():
    """Confianza 60: no alcanza para rechazar."""
    decision, motivo = decidir(propietario={"id": "otro_empleado", "confianza": 60})
    assert decision == "Pendiente" and "sin certeza" in motivo


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_la_ia_deja_pendiente_si_no_reconoce_de_quien_es():
    """No encontró al dueño."""
    decision, motivo = decidir(propietario={"id": None, "confianza": 0})
    assert decision == "Pendiente" and "No se reconoció a quién" in motivo


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_la_ia_rechaza_si_no_se_cumple_un_criterio():
    """El motivo trae el criterio y lo que vio la IA."""
    decision, motivo = decidir(criterios=[{"texto": "Trae la edad", "cumple": False, "motivo": "no viene la edad"}])
    assert decision == "Rechazado" and "No cumple: Trae la edad (no viene la edad)." in motivo


VIGENTE = {"texto": "Está vigente a la fecha de carga", "cumple": False, "motivo": "ya venció"}


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_no_rechaza_por_vigencia_si_la_fecha_leida_sigue_vigente():
    """La IA leyó 2027-01-31 y aun así dijo que ya venció: lo revisa una persona, que ve las dos cosas."""
    decision, motivo = decidir(criterios=[VIGENTE])
    assert decision == "Pendiente" and "Está vigente a la fecha de carga (ya venció)" in motivo and "2027-01-31" in motivo


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_no_rechaza_por_vigencia_el_dia_que_vence():
    """El último día todavía cuenta como vigente."""
    decision, _ = decidir(criterios=[VIGENTE], campos={"vigencia_fin": HOY}, capturada=HOY)
    assert decision == "Pendiente"


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_no_rechaza_por_vigencia_si_por_su_emision_sigue_vigente():
    """El archivo solo trae su emisión: cuenta el vencimiento calculado."""
    decision, motivo = decidir(criterios=[VIGENTE], campos={}, calculada="2027-01-31")
    assert decision == "Pendiente" and "2027-01-31" in motivo


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia")
def test_un_acuse_vigente_no_se_rechaza_por_el_criterio_de_vigencia(cliente_con_umbral, mocker):
    """Todo el recorrido: el vencimiento sale de su emisión y el requerimiento."""
    assert decidir_acuse(cliente_con_umbral, mocker, "2026-07-10", criterios=[VIGENTE]) == "Pendiente"


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_rechaza_por_vigencia_si_no_se_leyo_cuando_vence():
    """Sin una fecha que la contradiga, cuenta lo que dijo la IA aunque se haya capturado otra."""
    decision, motivo = decidir(criterios=[VIGENTE], campos={})
    assert decision == "Rechazado" and VIGENTE["texto"] in motivo


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_otro_criterio_incumplido_rechaza_sin_mencionar_la_vigencia():
    """Al contratista solo le llega lo que de verdad debe corregir."""
    otro = {"texto": "Trae la edad", "cumple": False, "motivo": "no viene"}
    decision, motivo = decidir(criterios=[VIGENTE, otro])
    assert decision == "Rechazado" and "Trae la edad" in motivo and VIGENTE["texto"] not in motivo


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_la_ia_deja_pendiente_si_no_pudo_confirmar_un_criterio():
    """Un criterio sin respuesta no aprueba ni rechaza."""
    decision, motivo = decidir(criterios=[{"texto": "Trae la edad", "cumple": None, "motivo": ""}])
    assert decision == "Pendiente" and "No se pudo confirmar: Trae la edad" in motivo


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_la_ia_aprueba_si_se_cumplen_los_criterios():
    """El motivo del criterio cumplido no sale."""
    assert decidir(criterios=[{"texto": "Trae la edad", "cumple": True, "motivo": "dice 34 años"}]) == ("Aprobado", "")


@pytest.fixture
def cuenta_con_umbral_90(accesos_no_api, mocker):
    """El umbral es global de la cuenta y vive en la empresa propia (forma Empresas)."""
    acc = accesos_no_api
    acc.campo_umbral = acc.ctr_f["empresas"]["ia_umbral_aprobacion"]
    mocker.patch.object(acc, "EMPRESAS_FORM", 9100, create=True)
    mocker.patch.object(acc, "ctr_empresa_propia", return_value={"_id": "e1", "answers": {"x": 1, acc.campo_umbral: 90}})
    mocker.patch.object(acc, "ctr_empresa_activa_id", return_value="e1")
    acc.patch_empresa = mocker.patch.object(acc, "_ctr_patch")
    return acc


def revisar_umbral(acc, valor, guardado):
    """Guarda el umbral sin perder los demás campos de la empresa."""
    assert acc.set_umbral_ia(valor) == {"umbral": guardado}
    answers = acc.patch_empresa.call_args.args[2]
    assert answers.get(acc.campo_umbral) == guardado and answers["x"] == 1


@pytest.mark.unit
@pytest.mark.target("set_umbral_ia")
def test_el_umbral_se_guarda_en_la_empresa_propia(cuenta_con_umbral_90):
    """Si falla, la cuenta aprueba con un umbral que nadie configuró o se pierde."""
    revisar_umbral(cuenta_con_umbral_90, 80, 80)


@pytest.mark.unit
@pytest.mark.target("set_umbral_ia")
def test_el_umbral_en_texto_se_guarda_como_numero(cuenta_con_umbral_90):
    """Un input lo manda como texto."""
    revisar_umbral(cuenta_con_umbral_90, "75", 75)


@pytest.mark.unit
@pytest.mark.target("set_umbral_ia")
def test_el_umbral_nulo_lo_apaga(cuenta_con_umbral_90):
    """Quita el campo de la empresa."""
    revisar_umbral(cuenta_con_umbral_90, None, None)


@pytest.mark.unit
@pytest.mark.target("set_umbral_ia")
def test_el_umbral_vacio_lo_apaga(cuenta_con_umbral_90):
    """Un input vacío también lo apaga."""
    revisar_umbral(cuenta_con_umbral_90, "", None)


@pytest.mark.unit
@pytest.mark.target("set_umbral_ia")
def test_el_umbral_solo_acepta_de_70_a_95(cuenta_con_umbral_90):
    """Menor, mayor o que no es número: se rechaza y no se guarda."""
    for malo in (50, 99, "abc"):
        with pytest.raises(Exception) as exc:
            cuenta_con_umbral_90.set_umbral_ia(malo)
        assert "umbral" in mensaje(exc).lower()
    cuenta_con_umbral_90.patch_empresa.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("set_umbral_ia")
def test_un_contratista_dentro_de_la_cuenta_no_puede_cambiar_el_umbral(cuenta_con_umbral_90):
    """Solo lo cambia un usuario de la empresa propia."""
    cuenta_con_umbral_90.ctr_empresa_activa_id.return_value = "contratista1"
    with pytest.raises(Exception) as exc:
        cuenta_con_umbral_90.set_umbral_ia(80)
    assert "empresa de la cuenta" in mensaje(exc)
    cuenta_con_umbral_90.patch_empresa.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia")
def test_el_cliente_relee_el_documento_y_lo_aprueba_a_nombre_de_la_ia(cliente_con_umbral, mocker):
    """
    La cuenta del cliente vuelve a leer el archivo con su propia IA (la
    lectura que manda el contratista no cuenta: la podría editar). Si llega
    al umbral queda Aprobado con revisor "IA (88 %)", fecha y la versión
    vigente con el mismo estatus. Si falla, un contratista se aprueba solo
    mandando "confianza 99", o no se sabe quién aprobó.
    """
    acc = cliente_con_umbral
    f, rec = _doc_pendiente(acc)
    mocker.patch.object(acc, "_ctr_get", return_value=rec)
    analizar = mocker.patch.object(acc, "analizar_documento", return_value=BUENA)
    patch = mocker.patch.object(acc, "_ctr_patch")

    assert acc.aprobar_documento_ia("d1") == "Aprobado"

    assert analizar.call_args.args[:3] == ({"name": "imss.pdf", "file_url": "https://x/imss.pdf"}, REQ, "emp1")
    assert analizar.call_args.kwargs["empresa_id"] == "ctr1"
    a = patch.call_args.args[2]
    apr = a[f["aprobaciones"]][0]
    assert apr[f["aprobacion_decision"]] == opt("Aprobado")
    assert apr[f["aprobacion_revisor"]] == "IA (88 %)" and apr[f["aprobacion_fecha"]]
    assert a[f["versiones"]][-1][f["version_estatus"]] == opt("Aceptado")


def revisar_que_la_ia_ni_lee(acc, mocker, decision, umbral):
    """
    Una revisión manual siempre manda sobre la IA y sin umbral ni siquiera
    se lee (no gasta IA). Si falla, la IA pisa el rechazo de un revisor o
    decide en cuentas que no lo pidieron.
    """
    acc.get_umbral_ia.return_value = {"umbral": umbral}
    _, rec = _doc_pendiente(acc, decision)
    mocker.patch.object(acc, "_ctr_get", return_value=rec)
    analizar = mocker.patch.object(acc, "analizar_documento", return_value=BUENA)
    patch = mocker.patch.object(acc, "_ctr_patch")

    assert acc.aprobar_documento_ia("d1") is None
    patch.assert_not_called()
    analizar.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia")
def test_la_ia_no_decide_si_ya_lo_reviso_una_persona(cliente_con_umbral, mocker):
    """Un revisor ya lo rechazó."""
    revisar_que_la_ia_ni_lee(cliente_con_umbral, mocker, "Rechazado", 80)


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia")
def test_la_ia_no_lee_el_documento_si_la_cuenta_no_tiene_umbral(cliente_con_umbral, mocker):
    """La cuenta no prendió la revisión automática."""
    revisar_que_la_ia_ni_lee(cliente_con_umbral, mocker, "Pendiente", None)


def se_avisa_al_contratista(acc, mocker, decidio):
    """
    Cuando la IA aprueba o rechaza, la decisión viaja de regreso a la cuenta
    del contratista igual que una manual (el rechazo con su motivo); si lo
    deja Pendiente no se manda nada. Si falla, el contratista nunca ve su
    documento aprobado ni sabe por qué se lo rechazaron.
    """
    mocker.patch.object(acc, "_ctr_get", return_value=_doc_pendiente(acc)[1])
    mocker.patch.object(acc, "analizar_documento", return_value=BUENA)
    mocker.patch.object(acc, "_ctr_patch")
    mocker.patch("lkf_addons.accesos.contratistas_documentos.doc_auto_decision", return_value=(decidio, "falta la firma"))
    avisar = mocker.patch.object(acc, "_doc_decidido")
    acc.aprobar_documento_ia_y_avisar("d1")
    return avisar.called


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia_y_avisar")
def test_lo_que_decide_la_ia_se_avisa_al_contratista(cliente_con_umbral, mocker):
    """Aprobado y Rechazado viajan."""
    assert se_avisa_al_contratista(cliente_con_umbral, mocker, "Aprobado") is True
    assert se_avisa_al_contratista(cliente_con_umbral, mocker, "Rechazado") is True


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia_y_avisar")
def test_lo_que_la_ia_deja_pendiente_no_se_avisa(cliente_con_umbral, mocker):
    """Pendiente es para el revisor del cliente."""
    assert se_avisa_al_contratista(cliente_con_umbral, mocker, "Pendiente") is False


def revisar_que_no_guarda(acc, mocker, antes, despues):
    """
    La lectura con IA tarda de 10 a 60 s. Si mientras tanto un revisor
    rechazó el documento o el contratista subió otra versión, la IA no
    guarda nada: relee el registro antes de guardar. Si falla, la IA borra
    un rechazo manual o aprueba una versión que nunca leyó.
    """
    mocker.patch.object(acc, "_ctr_get", side_effect=[antes, despues])
    mocker.patch.object(acc, "analizar_documento", return_value=BUENA)
    patch = mocker.patch.object(acc, "_ctr_patch")

    assert acc.aprobar_documento_ia("d1") is None
    patch.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia")
def test_la_ia_no_pisa_un_rechazo_manual_hecho_mientras_leia(cliente_con_umbral, mocker):
    """El revisor ganó."""
    _, antes = _doc_pendiente(cliente_con_umbral)
    _, despues = _doc_pendiente(cliente_con_umbral, "Rechazado")
    revisar_que_no_guarda(cliente_con_umbral, mocker, antes, despues)


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia")
def test_la_ia_no_aprueba_una_version_subida_mientras_leia(cliente_con_umbral, mocker):
    """Leyó la versión 1 y ya hay una 2."""
    f, antes = _doc_pendiente(cliente_con_umbral)
    _, despues = _doc_pendiente(cliente_con_umbral)
    despues["answers"][f["versiones"]].append({f["version_numero"]: 2})
    revisar_que_no_guarda(cliente_con_umbral, mocker, antes, despues)


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia")
def test_la_ia_rechaza_con_motivo_en_la_aprobacion_y_en_la_version(cliente_con_umbral, mocker):
    """
    Si un criterio no se cumple, la IA rechaza igual que un revisor: decisión
    Rechazado a nombre de "IA (88 %)", el motivo en su aprobación y en la
    versión (es lo que ve el contratista) y se recalcula el cumplimiento.
    Si falla, el contratista ve "Rechazado" sin saber qué corregir.
    """
    acc = cliente_con_umbral
    acc._doc_estatus.return_value = "Rechazado"
    f, rec = _doc_pendiente(acc)
    mocker.patch.object(acc, "_ctr_get", return_value=rec)
    lectura = {**BUENA, "criterios": [{"texto": "Trae la edad", "cumple": False, "motivo": "no viene la edad"}]}
    mocker.patch.object(acc, "analizar_documento", return_value=lectura)
    patch = mocker.patch.object(acc, "_ctr_patch")

    assert acc.aprobar_documento_ia("d1") == "Rechazado"

    a = patch.call_args.args[2]
    apr = a[f["aprobaciones"]][0]
    motivo = "No cumple: Trae la edad (no viene la edad)."
    assert apr[f["aprobacion_decision"]] == opt("Rechazado") and apr[f["aprobacion_revisor"]] == "IA (88 %)"
    assert apr[f["aprobacion_motivo"]] == motivo
    assert a[f["versiones"]][-1][f["version_motivo_rechazo"]] == motivo
    assert a[f["versiones"]][-1][f["version_estatus"]] == opt("Rechazado")
    acc._doc_recalcular.assert_called_once_with("ctr1", {"cli1"})


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia")
def test_la_ia_deja_pendiente_con_motivo_para_el_revisor(cliente_con_umbral, mocker):
    """
    Abajo del umbral la IA no decide, pero deja guardado por qué (revisor
    "IA (75 %)" y el motivo) para que el revisor lo vea; el documento sigue
    Pendiente, la versión sin motivo de rechazo y no se recalcula nada.
    Si falla, se pierde lo que leyó la IA y el revisor empieza de cero.
    """
    acc = cliente_con_umbral
    acc._doc_estatus.return_value = "Por revisar"
    f, rec = _doc_pendiente(acc)
    mocker.patch.object(acc, "_ctr_get", return_value=rec)
    mocker.patch.object(acc, "analizar_documento", return_value={**BUENA, "confianza": 75})
    patch = mocker.patch.object(acc, "_ctr_patch")

    assert acc.aprobar_documento_ia("d1") == "Pendiente"

    a = patch.call_args.args[2]
    apr = a[f["aprobaciones"]][0]
    assert apr[f["aprobacion_decision"]] == opt("Pendiente") and apr[f["aprobacion_revisor"]] == "IA (75 %)"
    assert "Confianza" in apr[f["aprobacion_motivo"]]
    assert f["version_motivo_rechazo"] not in a[f["versiones"]][-1]
    acc._doc_recalcular.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("analizar_documento")
def test_la_ia_revisa_los_criterios_del_requerimiento_esperado(accesos_no_api, mocker):
    """
    Cada requerimiento trae sus criterios de revisión (de fábrica según el
    tipo, y cada cliente pone los suyos). La IA los recibe en el prompt solo
    para el requerimiento esperado y regresa si cumple cada uno, en el mismo
    orden; un criterio que no se cumple sale como aviso para el contratista.
    Si falla, la IA aprueba un documento "muy chido" pero sin la edad.
    """
    acc = accesos_no_api
    hoy_fijo(acc, mocker)
    mocker.patch.object(acc, "ai", object(), create=True)
    mocker.patch.object(acc, "ctr_empresa_activa_id", return_value="ctr1")
    mocker.patch.object(acc, "ctr_empresa_propia", return_value={"_id": "ctr1"})
    mocker.patch.object(acc, "_dia_empresa", return_value={"id": "ctr1", "razon_social": "Ctr", "rfc": "", "nrps": []})
    mocker.patch.object(acc, "_dia_empleados", return_value=[])
    mocker.patch.object(acc, "_dia_duplicado", return_value=None)
    mocker.patch.object(acc, "_dia_requerimientos", return_value=[
        {"id": REQ, "nombre": "Licencia", "ambito": "Persona", "criterios": ["Está vigente", "Trae la edad"]},
        {"id": "r2", "nombre": "CSF", "ambito": "Empresa", "criterios": ["Criterio de otro requerimiento"]},
    ])
    llamar = mocker.patch.object(acc, "_dia_llamar", return_value={
        "legible": True, "confianza": 90, "requerimiento": {"id": REQ, "confianza": 90},
        "criterios": [{"cumple": True, "motivo": "vence en 2027"}, {"cumple": False, "motivo": "no viene la edad"}]})

    out = acc.analizar_documento({"file_url": "https://x/lic.jpg"}, REQ)

    prompt = llamar.call_args.args[1]
    assert 0 < prompt.find("Está vigente") < prompt.find("Trae la edad")
    assert "Criterio de otro requerimiento" not in prompt
    assert out["criterios"] == [{"texto": "Está vigente", "cumple": True, "motivo": "vence en 2027"},
                                {"texto": "Trae la edad", "cumple": False, "motivo": "no viene la edad"}]
    assert any(x["titulo"] == "No cumple: Trae la edad" and x["nivel"] == "aviso" for x in out["alertas"])


@pytest.mark.unit
@pytest.mark.target("review_documento")
def test_una_persona_puede_cambiar_lo_que_decidio_la_ia(accesos_no_api, mocker):
    """
    Lo que decidió la IA no es final: un revisor del cliente puede volver a
    revisarlo y su decisión reemplaza la de la IA (revisor, motivo y la
    versión sin el motivo de rechazo anterior). Si falla, un rechazo
    equivocado de la IA se queda para siempre.
    """
    acc = accesos_no_api
    f = acc.ctr_f["documentos_de_cumplimiento"]
    rec = {"_id": "d1", "answers": {
        f["dueno_empresa_id"]: "ctr1",
        f["compartido_con"]: [{f["compartido_con_id"]: "cli1", f["compartido_con_nombre"]: "Cliente Uno"}],
        f["aprobaciones"]: [{f["aprobacion_cliente_id"]: "cli1", f["aprobacion_cliente"]: "Cliente Uno",
                             f["aprobacion_decision"]: opt("Rechazado"), f["aprobacion_revisor"]: "IA (88 %)",
                             f["aprobacion_motivo"]: "No cumple: Trae la edad."}],
        f["versiones"]: [{f["version_numero"]: 1, f["version_motivo_rechazo"]: "No cumple: Trae la edad."}],
    }}
    mocker.patch.object(acc, "_doc_requiere_forma")
    mocker.patch.object(acc, "ctr_empresa_activa_id", return_value="cli1")
    mocker.patch.object(acc, "_doc_visible", return_value=rec)
    mocker.patch.object(acc, "_ctr_autor", return_value="Revisor Humano")
    mocker.patch.object(acc, "_doc_estatus", return_value="Aceptado")
    mocker.patch.object(acc, "_doc_recalcular")
    mocker.patch.object(acc, "get_documento", return_value={})
    patch = mocker.patch.object(acc, "_ctr_patch")

    acc.review_documento("d1", "Aprobado")

    a = patch.call_args.args[2]
    apr, = a[f["aprobaciones"]]
    assert apr[f["aprobacion_decision"]] == opt("Aprobado") and apr[f["aprobacion_revisor"]] == "Revisor Humano"
    assert f["aprobacion_motivo"] not in apr
    assert f["version_motivo_rechazo"] not in a[f["versiones"]][-1]


def revisar_respuesta_rota(acc, mocker, respuesta):
    """
    Si el modelo regresa algo que no es su JSON (sin "legible"), es falla de
    la IA, no del documento: se avisa como error y no se rechaza al
    contratista con "No se pudo leer". Si falla, la IA rechaza documentos
    buenos cada vez que el modelo responde mal.
    """
    hoy_fijo(acc, mocker)
    mocker.patch.object(acc, "ai", object(), create=True)
    mocker.patch.object(acc, "ctr_empresa_activa_id", return_value="ctr1")
    mocker.patch.object(acc, "ctr_empresa_propia", return_value={"_id": "ctr1"})
    mocker.patch.object(acc, "_dia_empresa", return_value={"id": "ctr1", "razon_social": "Ctr", "rfc": "", "nrps": []})
    mocker.patch.object(acc, "_dia_empleados", return_value=[])
    mocker.patch.object(acc, "_dia_requerimientos", return_value=[])
    mocker.patch.object(acc, "_dia_llamar", return_value=respuesta)

    with pytest.raises(Exception) as exc:
        acc.analizar_documento({"file_url": "https://x/lic.jpg"}, REQ)
    assert "lectura válida" in mensaje(exc)


@pytest.mark.unit
@pytest.mark.target("analizar_documento")
def test_un_json_de_la_ia_sin_legible_es_error_y_no_documento_ilegible(accesos_no_api, mocker):
    """Contestó JSON, pero incompleto."""
    revisar_respuesta_rota(accesos_no_api, mocker, {"confianza": 90})


@pytest.mark.unit
@pytest.mark.target("analizar_documento")
def test_un_texto_de_la_ia_es_error_y_no_documento_ilegible(accesos_no_api, mocker):
    """No contestó JSON."""
    revisar_respuesta_rota(accesos_no_api, mocker, "texto")


@pytest.mark.unit
@pytest.mark.target("_dia_requerimientos")
def test_los_criterios_se_leen_del_requerimiento_guardado(accesos_no_api, mocker):
    """
    Los criterios que la IA revisa salen del grupo de criterios de la forma
    de requerimientos (sin renglones vacíos). Si falla, la IA nunca recibe
    los criterios que capturó el cliente.
    """
    acc = accesos_no_api
    f = acc.ctr_f["requerimientos_de_cumplimiento"]
    mocker.patch.object(acc, "REQUERIMIENTOS_FORM", 9200, create=True)
    mocker.patch.object(acc, "_ctr_find", return_value=[{"_id": REQ, "answers": {
        f["nombre"]: "Licencia", f["ambito"]: opt("Persona"),
        f["criterios"]: [{f["criterio"]: "Trae la edad"}, {f["criterio"]: "  "}, {}]}}])

    assert acc._dia_requerimientos() == [{"id": REQ, "nombre": "Licencia", "ambito": "Persona",
                                          "criterios": ["Trae la edad"], "prompt_ia": ""}]


@pytest.mark.unit
@pytest.mark.target("doc_out")
def test_el_cliente_ve_su_aprobacion_con_revisor_y_motivo(accesos_no_api, mocker):
    """
    El front sabe que decidió la IA por mi_aprobacion (revisor "IA (N %)" y
    motivo) para dejar revisarlo otra vez y mostrar por qué. Si falla, un
    rechazo de la IA no se puede corregir desde la pantalla.
    """
    acc = accesos_no_api
    f = acc.ctr_f["documentos_de_cumplimiento"]
    mocker.patch.object(acc, "_doc_estatus", return_value="Rechazado")
    rec = {"_id": "d1", "answers": {f["aprobaciones"]: [
        {f["aprobacion_cliente_id"]: "cli1", f["aprobacion_cliente"]: "Cliente Uno", f["aprobacion_decision"]: opt("Rechazado"),
         f["aprobacion_revisor"]: "IA (88 %)", f["aprobacion_motivo"]: "No cumple: Trae la edad."},
        {f["aprobacion_cliente_id"]: "cli2", f["aprobacion_cliente"]: "Cliente Dos", f["aprobacion_decision"]: opt("Pendiente")}]}}

    out = acc.doc_out(rec, "cli1")

    assert out["mi_decision"] == "Rechazado"
    assert out["mi_aprobacion"] == {"decision": "Rechazado", "revisor": "IA (88 %)", "motivo": "No cumple: Trae la edad."}
    assert "mi_aprobacion" not in acc.doc_out(rec)


def aprobacion_que_viaja(acc, mocker, decision):
    """
    Cuando la IA deja un documento Pendiente, su nota ("confianza menor al
    umbral") es para el revisor del cliente: si la decisión viaja (por ejemplo
    al comentar) va sin revisor ni motivo. Un rechazo sí lleva los dos. Si
    falla, el contratista ve "IA (75 %)" como si ya hubieran decidido.
    """
    f = acc.ctr_f["documentos_de_cumplimiento"]
    apr = {f["aprobacion_cliente_id"]: "cli1", f["aprobacion_decision"]: opt(decision),
           f["aprobacion_revisor"]: "IA (75 %)", f["aprobacion_motivo"]: "Nota", f["aprobacion_fecha"]: "2026-06-15"}
    mocker.patch.object(acc, "_ctr_get", return_value={"_id": "d1", "answers": {
        f["dueno_empresa_id"]: "ctr1", f["aprobaciones"]: [apr]}})
    mocker.patch.object(acc, "ctr_empresa_propia", return_value={"_id": "cli1"})
    mocker.patch.object(acc, "_ctr_find", return_value={"_id": "rel1"})
    mocker.patch.object(acc, "sync_conexion", return_value={"x": 1})
    llamar = mocker.patch.object(acc, "sync_llamar")

    acc.sync_decision_documento("d1")

    va = llamar.call_args.args[2]["aprobacion"]
    assert va[f["aprobacion_decision"]] == opt(decision)
    return va


@pytest.mark.unit
@pytest.mark.target("sync_decision_documento")
def test_la_nota_de_la_ia_en_pendiente_no_viaja_al_contratista(accesos_no_api, mocker):
    """Va sin revisor ni motivo."""
    f = accesos_no_api.ctr_f["documentos_de_cumplimiento"]
    va = aprobacion_que_viaja(accesos_no_api, mocker, "Pendiente")
    assert f["aprobacion_revisor"] not in va and f["aprobacion_motivo"] not in va


@pytest.mark.unit
@pytest.mark.target("sync_decision_documento")
def test_el_motivo_de_un_rechazo_de_la_ia_si_viaja_al_contratista(accesos_no_api, mocker):
    """Va con revisor y motivo."""
    f = accesos_no_api.ctr_f["documentos_de_cumplimiento"]
    va = aprobacion_que_viaja(accesos_no_api, mocker, "Rechazado")
    assert va[f["aprobacion_revisor"]] == "IA (75 %)" and va[f["aprobacion_motivo"]] == "Nota"


def se_revisa_lo_que_subio(acc, mocker, dueno="ctr1", compartido=("cli1",), umbral=80, revisor=None):
    """
    Un contratista que trabaja dentro de la cuenta del cliente sube su documento
    ahí mismo: no pasa por la sync y antes la IA nunca lo revisaba. Con el umbral
    prendido se revisa igual que los que llegan de otra cuenta, y con la sesión de
    quien lo subió (sin ella LinkaForm rechaza el guardado). Regresa el id que
    revisó la IA o None.
    """
    from linkaform_api.request_context import get_current_jwt_raw, set_current_user

    set_current_user({"user_id": 1}, "jwt-del-que-subio")
    acc.get_umbral_ia.return_value = {"umbral": umbral}
    f = acc.ctr_f["documentos_de_cumplimiento"]
    mocker.patch.object(acc, "DOCUMENTOS_FORM", 1, create=True)
    mocker.patch.object(acc, "_ctr_get", return_value={"_id": "d1", "answers": {
        f["dueno_empresa_id"]: dueno, f["compartido_con"]: [{f["compartido_con_id"]: c} for c in compartido],
        f["aprobaciones"]: [{f["aprobacion_cliente_id"]: "cli1", f["aprobacion_revisor"]: revisor}]}})
    termino, visto = threading.Event(), []

    def revisar(documento_id):
        visto.append((documento_id, get_current_jwt_raw()))
        termino.set()

    mocker.patch.object(acc, "aprobar_documento_ia_y_avisar", side_effect=revisar)
    acc._ia_si_es_mi_contratista("d1")
    termino.wait(2 if dueno != "cli1" and "cli1" in compartido and umbral and not revisor else 0.2)
    set_current_user({}, None)
    if not visto:
        return None
    assert visto[0][1] == "jwt-del-que-subio", "El hilo perdió la sesión de quien subió el documento"
    return visto[0][0]


@pytest.mark.unit
@pytest.mark.target("_ia_si_es_mi_contratista")
def test_la_ia_revisa_lo_que_un_contratista_sube_en_la_cuenta_del_cliente(cliente_con_umbral, mocker):
    """El caso principal: es de un contratista y está compartido con la cuenta."""
    assert se_revisa_lo_que_subio(cliente_con_umbral, mocker) == "d1"


@pytest.mark.unit
@pytest.mark.target("_ia_si_es_mi_contratista")
def test_la_ia_no_revisa_los_documentos_de_la_propia_cuenta(cliente_con_umbral, mocker):
    """La cuenta no se aprueba a sí misma."""
    assert se_revisa_lo_que_subio(cliente_con_umbral, mocker, dueno="cli1") is None


@pytest.mark.unit
@pytest.mark.target("_ia_si_es_mi_contratista")
def test_la_ia_no_revisa_lo_que_no_se_compartio_con_la_cuenta(cliente_con_umbral, mocker):
    """El contratista lo compartió con otro cliente."""
    assert se_revisa_lo_que_subio(cliente_con_umbral, mocker, compartido=("cli2",)) is None


@pytest.mark.unit
@pytest.mark.target("_ia_si_es_mi_contratista")
def test_la_ia_no_revisa_lo_subido_en_la_cuenta_con_el_umbral_apagado(cliente_con_umbral, mocker):
    """Sin umbral no se gasta IA."""
    assert se_revisa_lo_que_subio(cliente_con_umbral, mocker, umbral=None) is None


@pytest.mark.unit
@pytest.mark.target("_ia_si_es_mi_contratista")
def test_la_ia_no_vuelve_a_leer_lo_que_ya_dejo_pendiente(cliente_con_umbral, mocker):
    """Compartirlo con otro cliente no cambia el archivo: leerlo otra vez es gasto de más."""
    assert se_revisa_lo_que_subio(cliente_con_umbral, mocker, revisor="IA (60 %)") is None


def lanza_la_ia(acc, mocker, metodo, *args, falla=False):
    """Corre `metodo` con el guardado de la clase base simulado y regresa (lo que
    respondió, los documentos que pasó a la IA)."""
    base = next(c for c in type(acc).__mro__ if metodo in vars(c) and "contratistas_documentos" in c.__module__)
    mocker.patch.object(base, metodo, return_value={"id": "d1"})
    mocker.patch.object(acc, "_sync_en_fondo")
    ia = mocker.patch.object(acc, "_ia_si_es_mi_contratista", side_effect=RuntimeError("sin red") if falla else None)
    ia.__name__ = "ia"
    return getattr(acc, metodo)(*args), [c.args[0] for c in ia.call_args_list]


@pytest.mark.unit
@pytest.mark.target("upload_documento")
def test_subir_un_documento_lo_pasa_a_la_ia(accesos_no_api, mocker):
    """Sin esta llamada los documentos subidos en la cuenta nunca se revisan solos."""
    assert lanza_la_ia(accesos_no_api, mocker, "upload_documento", {})[1] == ["d1"]


@pytest.mark.unit
@pytest.mark.target("update_compartido_documento")
def test_compartir_un_documento_lo_pasa_a_la_ia(accesos_no_api, mocker):
    """Se subió sin compartir y después se compartió con la cuenta."""
    assert lanza_la_ia(accesos_no_api, mocker, "update_compartido_documento", "d1", [])[1] == ["d1"]


@pytest.mark.unit
@pytest.mark.target("upload_documento")
def test_una_falla_al_lanzar_la_ia_no_tumba_la_subida(accesos_no_api, mocker):
    """
    El documento ya se guardó: si responde error, la persona lo vuelve a subir y
    queda duplicado.
    """
    assert lanza_la_ia(accesos_no_api, mocker, "upload_documento", {}, falla=True)[0] == {"id": "d1"}


@pytest.mark.unit
@pytest.mark.target("get_documento")
def test_el_contratista_no_ve_que_la_ia_lo_dejo_pendiente(accesos_no_api):
    """La nota, el revisor y la fecha de un Pendiente son solo para el cliente que decide."""
    acc = accesos_no_api
    f = acc.ctr_f["documentos_de_cumplimiento"]
    rec = {"_id": "d1", "answers": {f["dueno_empresa_id"]: "ctr1", f["aprobaciones"]: [{
        f["aprobacion_cliente_id"]: "cli1", f["aprobacion_decision"]: "pendiente", f["aprobacion_motivo"]: "dudas",
        f["aprobacion_revisor"]: "IA (60 %)", f["aprobacion_fecha"]: "2026-06-15 10:00:00"}]}}

    def ve(empresa):
        return {"revisor", "fecha", "motivo"} & set(acc.doc_out(rec, empresa)["aprobaciones"][0])

    assert ve("cli1") == {"revisor", "fecha", "motivo"}
    assert ve("ctr1") == set()
