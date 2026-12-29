# coding: utf-8

"""Contratistas: documentos y decisiones que llegan de la otra cuenta (sync).

Back: contratistas_sync.py (_sync_in_documento, _sync_in_decision_documento). La
otra cuenta puede mandar cualquier cosa: aquí se cuida qué se le cree. Se corren a
mano (no están en test_unit_cases.py).
"""

import pytest
import simplejson

from ..data.contratistas_data import CLIENTE, CONTRATISTA, OTRO_CLIENTE
from .ayudas_documentos import DOC, REL, REQ, con_requerimiento, documento_sync, lectura, opt, recibir
from .test_unit_cases import mensaje

pytestmark = pytest.mark.back("sanic")

EMPLEADO = "6900000000000000000000e9"


def decision(c):
    from lkf_addons.accesos.contratistas_contratos import label

    return [label(["Aprobado", "Rechazado", "Pendiente"], x[c.f["aprobacion_decision"]])
            for x in c.guardado[c.f["aprobaciones"]]]


def no_entra(c, answers, dice):
    """`dice`: palabras del aviso, para que otro error no cuente como la regla."""
    with pytest.raises(Exception) as exc:  # LKFException, armada por la instancia
        recibir(c, answers)
    assert dice in mensaje(exc)
    assert c.guardado is None, "Se guardó un documento que se debía rechazar"


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento")
def test_un_contratista_no_puede_mandar_su_documento_ya_aprobado(cuenta_sync):
    """
    La aprobación nunca viene de fuera: un documento nuevo entra Pendiente aunque
    diga Aprobado. Si falla, el contratista entra a la caseta aprobándose solo.
    """
    recibir(cuenta_sync, documento_sync(cuenta_sync, "Aprobado"))
    assert decision(cuenta_sync) == ["Pendiente"]


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento")
def test_una_version_nueva_regresa_el_documento_a_pendiente(cuenta_sync):
    """Lo aprobado fue el archivo anterior."""
    cuenta_sync.doc = documento_sync(cuenta_sync, "Aprobado", versiones=1)
    recibir(cuenta_sync, documento_sync(cuenta_sync, "Aprobado", versiones=2))
    assert decision(cuenta_sync) == ["Pendiente"]


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento")
def test_reenviar_la_misma_version_conserva_la_decision_del_cliente(cuenta_sync):
    """
    Un comentario vuelve a mandar el documento completo. Si falla, comentar borra
    la aprobación.
    """
    cuenta_sync.doc = documento_sync(cuenta_sync, "Aprobado")
    recibir(cuenta_sync, documento_sync(cuenta_sync, "Pendiente"))
    assert decision(cuenta_sync) == ["Aprobado"]


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento")
def test_el_cliente_no_ve_con_quien_mas_se_compartio(cuenta_sync):
    """Los otros clientes del contratista no se le cuentan a este."""
    recibir(cuenta_sync, documento_sync(cuenta_sync))
    assert [x[cuenta_sync.f["compartido_con_id"]] for x in cuenta_sync.guardado[cuenta_sync.f["compartido_con"]]] == [CLIENTE]


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento")
def test_no_entra_un_documento_que_no_se_compartio_con_el_cliente(cuenta_sync):
    """Solo está compartido con otro cliente."""
    no_entra(cuenta_sync, documento_sync(cuenta_sync, compartido_con=[{cuenta_sync.f["compartido_con_id"]: OTRO_CLIENTE}]),
             "no está compartido")


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento")
def test_no_entra_el_documento_de_un_empleado_sin_contrato(cuenta_sync):
    """El empleado no está ligado a ningún contrato con este cliente."""
    cuenta_sync.en_contrato = False
    no_entra(cuenta_sync, documento_sync(cuenta_sync, dueno_tipo=opt("Persona"), dueno_empleado_id=EMPLEADO), "ningún contrato")


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento")
def test_no_se_pisa_el_documento_de_otra_empresa(cuenta_sync):
    """El id que manda ya es de otra empresa en esta cuenta."""
    cuenta_sync.doc = documento_sync(cuenta_sync, dueno_empresa_id=OTRO_CLIENTE)
    no_entra(cuenta_sync, documento_sync(cuenta_sync), "de otra empresa")


def al_reenviar(c, **cambia):
    """(decisión, vigencia que sigue contando, estatus de la versión) de un documento aprobado que
    llega otra vez con la misma versión y `cambia`. Lo aprobado es lo que el cliente revisó: si
    falla, el contratista altera su registro y entra con un documento vencido o que nadie vio."""
    f = c.f
    revisado = {"archivo": archivo("ine.pdf"), "vigencia_fin": "2026-12-31", "en_ceros": opt("No")}
    c.doc = documento_sync(c, "Aprobado", versiones=[{
        f["version_numero"]: 1, f["version_archivo"]: archivo("ine.pdf"), f["version_estatus"]: opt("Aceptado")}], **revisado)
    recibir(c, documento_sync(c, "Aprobado", versiones=[{
        f["version_numero"]: 1, f["version_archivo"]: cambia.pop("en_version", archivo("ine.pdf"))}], **{**revisado, **cambia}))
    apr = c.guardado[f["aprobaciones"]][0]
    return decision(c)[0], apr.get(f["aprobacion_previa_vence"]), c.guardado[f["versiones"]][0][f["version_estatus"]]


def archivo(nombre):
    return [{"file_name": nombre, "file_url": f"https://x/{nombre}"}]


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento", "_doc_cambio_contenido")
def test_reenviar_lo_mismo_conserva_lo_aprobado(cuenta_sync):
    """Comentar o el cuadre diario lo reenvían. Un dato vacío es igual que no mandarlo."""
    assert al_reenviar(cuenta_sync, vigencia_inicio="") == ("Aprobado", None, opt("Aceptado"))


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento", "_doc_cambio_contenido")
def test_cambiar_la_vigencia_sin_version_nueva_lo_regresa_a_pendiente(cuenta_sync):
    """Mientras lo revisan cuenta la vigencia que se aprobó, no la que mandan."""
    assert al_reenviar(cuenta_sync, vigencia_fin="2030-12-31") == ("Pendiente", "2026-12-31", opt("Por revisar"))


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento", "_doc_cambio_contenido")
def test_cambiar_solo_el_inicio_de_la_vigencia_lo_regresa_a_pendiente(cuenta_sync):
    """El inicio también es parte de lo que el cliente revisó."""
    assert al_reenviar(cuenta_sync, vigencia_inicio="2026-01-01") == ("Pendiente", "2026-12-31", opt("Por revisar"))


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento", "_doc_cambio_contenido")
def test_la_misma_vigencia_con_hora_no_cuenta_como_alterada(cuenta_sync):
    """Es el mismo día escrito de otra forma: no debe perder lo aprobado."""
    assert al_reenviar(cuenta_sync, vigencia_fin="2026-12-31 00:00:00") == ("Aprobado", None, opt("Aceptado"))


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento", "_doc_cambio_contenido")
def test_cambiar_el_archivo_sin_version_nueva_lo_regresa_a_pendiente(cuenta_sync):
    """El cliente aprobó otro archivo."""
    assert al_reenviar(cuenta_sync, archivo=archivo("otro.pdf"))[0] == "Pendiente"


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento", "_doc_cambio_contenido")
def test_cambiar_el_archivo_de_la_version_lo_regresa_a_pendiente(cuenta_sync):
    """El historial también es lo que se revisó."""
    assert al_reenviar(cuenta_sync, en_version=archivo("otro.pdf"))[0] == "Pendiente"


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento", "_doc_cambio_contenido")
def test_marcarlo_en_ceros_sin_version_nueva_lo_regresa_a_pendiente(cuenta_sync):
    """En ceros también cumple, y el cliente no lo aprobó así."""
    assert al_reenviar(cuenta_sync, en_ceros=opt("Sí"))[0] == "Pendiente"


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento", "_doc_cambio_contenido")
def test_dos_cambios_seguidos_conservan_la_vigencia_que_se_aprobo(cuenta_sync):
    """Al segundo ya está Pendiente: no toma como aprobada la vigencia del primero."""
    c, f = cuenta_sync, cuenta_sync.f
    al_reenviar(c, vigencia_fin="2030-12-31")
    c.doc = c.guardado
    recibir(c, documento_sync(c, "Aprobado", vigencia_fin="2031-12-31"))
    assert (decision(c)[0], c.guardado[f["aprobaciones"]][0][f["aprobacion_previa_vence"]]) == ("Pendiente", "2026-12-31")


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento", "_doc_cambio_contenido")
def test_mandar_menos_versiones_lo_regresa_a_pendiente(cuenta_sync):
    """Quitar versiones también cambia lo que se revisó."""
    c = cuenta_sync
    c.doc = documento_sync(c, "Aprobado", versiones=2)
    recibir(c, documento_sync(c, "Aprobado", versiones=1))
    assert decision(c)[0] == "Pendiente"


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento")
def test_la_ia_no_revisa_un_documento_alterado(cuenta_sync, mocker):
    """No compara la vigencia capturada con la que lee: aprobaría la que inventó el contratista."""
    c = cuenta_sync
    mocker.patch.object(c.acc, "get_umbral_ia", return_value={"umbral": 80})
    ia = mocker.patch.object(c.acc, "_sync_revisar_con_ia")
    al_reenviar(c, vigencia_fin="2030-12-31")
    ia.assert_called_once_with(c.acc, [])


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento")
def test_una_version_vieja_con_otro_archivo_ya_no_sale_aceptada(cuenta_sync):
    """El historial no puede decir que se aceptó un archivo que nadie vio. La que no cambió sigue igual."""
    c, f = cuenta_sync, cuenta_sync.f

    def versiones(*nombres, **mas):
        return [{f["version_archivo"]: archivo(n), **mas} for n in nombres]

    c.doc = documento_sync(c, "Aprobado", versiones=versiones("a.pdf", "b.pdf", **{f["version_estatus"]: opt("Aceptado")}))
    recibir(c, documento_sync(c, "Aprobado", versiones=versiones("otro.pdf", "b.pdf", "c.pdf")))
    assert [v[f["version_estatus"]] for v in c.guardado[f["versiones"]]] == [opt("Por revisar"), opt("Aceptado"), opt("Por revisar")]


def rechazado_y_otro_archivo(c, *archivos):
    """(decisión, motivo que queda en la versión 1) de uno rechazado que llega con `archivos`."""
    f = c.f
    c.doc = documento_sync(c, "Rechazado", versiones=[{
        f["version_archivo"]: archivo("ine.pdf"), f["version_estatus"]: opt("Rechazado"), f["version_motivo_rechazo"]: "Borroso"}])
    recibir(c, documento_sync(c, "Rechazado", versiones=[{f["version_archivo"]: archivo(a)} for a in archivos]))
    return decision(c)[0], c.guardado[f["versiones"]][0].get(f["version_motivo_rechazo"])


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento")
def test_alterar_un_rechazado_no_le_quita_el_rechazo(cuenta_sync):
    """Si volviera a Pendiente, el contratista borraría el rechazo y su motivo."""
    assert rechazado_y_otro_archivo(cuenta_sync, "otro.pdf") == ("Rechazado", "Borroso")


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento")
def test_la_version_nueva_de_un_rechazado_se_revisa_y_conserva_el_motivo(cuenta_sync):
    """El motivo sigue en el historial aunque también cambien el archivo rechazado."""
    assert rechazado_y_otro_archivo(cuenta_sync, "otro.pdf", "nuevo.pdf") == ("Pendiente", "Borroso")


def solo_con_emision(c, versiones=1, **otros):
    """Así llega: sin vencimiento, porque la vigencia del requerimiento solo se conoce aquí."""
    return documento_sync(c, "Aprobado", versiones=versiones, requerimiento_id=REQ,
                          lectura_ia=simplejson.dumps(lectura()), **otros)


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento", "_doc_poner_vencimiento")
def test_al_recibirlo_vence_segun_el_requerimiento_del_cliente(cuenta_sync, mocker):
    """10 de junio + 30 días. Sin esto, si una persona lo aprueba nunca vence."""
    c = cuenta_sync
    con_requerimiento(c.acc, mocker)
    recibir(c, solo_con_emision(c))
    assert c.guardado[c.f["vigencia_fin"]] == "2026-07-10"


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento")
def test_reenviar_uno_calculado_no_lo_regresa_a_pendiente(cuenta_sync, mocker):
    """Vuelve a llegar vacío, y el cliente ya cambió la vigencia a 60 días: se queda lo que aprobó."""
    c = cuenta_sync
    con_requerimiento(c.acc, mocker, (60, "días"))
    c.doc = solo_con_emision(c, vigencia_fin="2026-07-10")
    recibir(c, solo_con_emision(c))
    assert (decision(c)[0], c.guardado[c.f["vigencia_fin"]]) == ("Aprobado", "2026-07-10")


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento")
def test_uno_ya_aprobado_sin_vencimiento_sigue_igual_al_reenviarlo(cuenta_sync, mocker):
    """Los de antes no regresan a Pendiente por un comentario. Tampoco se agrega el campo vacío:
    la IA lo toma como un cambio y descarta lo que estaba leyendo."""
    c = cuenta_sync
    con_requerimiento(c.acc, mocker)
    c.doc = solo_con_emision(c)
    c.doc.pop(c.f["vigencia_fin"], None)
    llega = solo_con_emision(c)
    llega.pop(c.f["vigencia_fin"], None)
    recibir(c, llega)
    assert decision(c)[0] == "Aprobado" and c.f["vigencia_fin"] not in c.guardado


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento")
def test_la_version_nueva_vence_segun_su_propia_emision(cuenta_sync, mocker):
    """No hereda el vencimiento de la anterior."""
    c = cuenta_sync
    con_requerimiento(c.acc, mocker)
    c.doc = solo_con_emision(c, vigencia_fin="2026-01-31")
    recibir(c, solo_con_emision(c, versiones=2))
    assert (decision(c)[0], c.guardado[c.f["vigencia_fin"]]) == ("Pendiente", "2026-07-10")


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento")
def test_con_otro_archivo_no_se_queda_el_vencimiento_del_anterior(cuenta_sync, mocker):
    """El revisor aprobaría el archivo nuevo con la fecha del viejo."""
    c = cuenta_sync
    con_requerimiento(c.acc, mocker)
    c.doc = solo_con_emision(c, vigencia_fin="2026-06-30", archivo=archivo("a.pdf"))
    recibir(c, solo_con_emision(c, archivo=archivo("b.pdf")))
    assert (decision(c)[0], c.guardado[c.f["vigencia_fin"]]) == ("Pendiente", "2026-07-10")


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento")
def test_con_otro_requerimiento_se_vuelve_a_calcular(cuenta_sync, mocker):
    """Cada requerimiento tiene su vigencia."""
    c = cuenta_sync
    con_requerimiento(c.acc, mocker)
    c.doc = solo_con_emision(c, vigencia_fin="2026-12-31")
    c.doc[c.f["requerimiento_id"]] = "otro"
    recibir(c, solo_con_emision(c))
    assert (decision(c)[0], c.guardado[c.f["vigencia_fin"]]) == ("Pendiente", "2026-07-10")


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento", "_doc_poner_vencimiento")
def test_la_constancia_de_una_sesion_llega_sin_vencimiento(cuenta_sync, mocker):
    """Su fecha es la del día de la sesión, no una emisión que leyó la IA."""
    c = cuenta_sync
    con_requerimiento(c.acc, mocker)
    recibir(c, documento_sync(c, "Aprobado", requerimiento_id=REQ, origen=opt("Sesión"), vigencia_inicio="2026-06-10"))
    assert not c.guardado.get(c.f["vigencia_fin"])


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento", "_doc_poner_vencimiento")
def test_un_acuse_con_la_emision_capturada_a_mano_vence_al_recibirlo(cuenta_sync, mocker):
    """La IA no leyó bien la emisión y la fecha se manda vacía para calcularla aquí: sin esto nunca vence."""
    c = cuenta_sync
    con_requerimiento(c.acc, mocker)
    leida = lectura(emision="junio de 2026", vence_calculado="2026-12-10")
    recibir(c, documento_sync(c, "Aprobado", requerimiento_id=REQ, vigencia_inicio="2026-06-10",
                              lectura_ia=simplejson.dumps(leida)))
    assert c.guardado.get(c.f["vigencia_fin"]) == "2026-07-10"


AHORA = "2026-06-15 12:00:00"


def fechas_guardadas(c, mocker, llegan, tenia=None):
    """Fechas de subida que quedan en la cuenta del cliente. Deciden qué documento cuenta en la
    caseta: si falla, el contratista deja uno viejo siempre primero mandando otra fecha."""
    f = c.f
    mocker.patch.object(c.acc, "_doc_ahora", return_value=AHORA)

    def con_fechas(fechas):
        return documento_sync(c, versiones=[{f["version_numero"]: n, f["version_fecha"]: x} for n, x in enumerate(fechas, 1)])

    c.doc = con_fechas(tenia) if tenia else None
    recibir(c, con_fechas(llegan))
    return [v.get(f["version_fecha"]) for v in c.guardado[f["versiones"]]]


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento", "fecha_subida")
def test_la_fecha_de_subida_que_llega_se_conserva(cuenta_sync, mocker):
    """Llegan en lotes: con la hora de llegada no se sabría cuál se subió después."""
    assert fechas_guardadas(cuenta_sync, mocker, ["2026-02-01 10:00:00"]) == ["2026-02-01 10:00:00"]


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento", "fecha_subida")
def test_una_subida_reciente_desde_otra_zona_horaria_se_conserva(cuenta_sync, mocker):
    """En Cancún es una hora más: no es una fecha futura."""
    assert fechas_guardadas(cuenta_sync, mocker, ["2026-06-15 12:59:00"]) == ["2026-06-15 12:59:00"]


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento")
def test_reenviar_corrige_una_fecha_futura_ya_guardada(cuenta_sync, mocker):
    """Si se quedara, el documento subiría al primer lugar al llegar ese día."""
    assert fechas_guardadas(cuenta_sync, mocker, ["2026-02-01 10:00:00"], tenia=["2027-01-15 00:00:00"]) == ["2026-02-01 10:00:00"]


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento")
def test_reenviar_no_le_pone_fecha_de_hoy_a_una_version_vieja(cuenta_sync, mocker):
    """Ninguna fecha sirve: sin ella cuenta la de creación. Con la de hoy quedaría delante del vigente."""
    futura = ["2027-01-15 00:00:00"]
    assert fechas_guardadas(cuenta_sync, mocker, futura, tenia=futura) == [None]


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento", "fecha_subida")
def test_una_fecha_de_subida_futura_se_cambia_por_la_de_llegada(cuenta_sync, mocker):
    """Con ella el documento quedaría primero. Dos días ya no los explica otra zona horaria."""
    assert fechas_guardadas(cuenta_sync, mocker, ["2026-06-17 12:00:00"]) == [AHORA]


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento", "fecha_subida")
def test_una_fecha_de_subida_que_no_se_entiende_se_cambia_por_la_de_llegada(cuenta_sync, mocker):
    """Como texto, "zzz" va después de cualquier fecha."""
    assert fechas_guardadas(cuenta_sync, mocker, ["zzz"]) == [AHORA]


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento")
def test_reenviar_no_cambia_la_fecha_de_una_version_que_ya_estaba(cuenta_sync, mocker):
    """Solo la versión nueva trae su fecha."""
    assert fechas_guardadas(cuenta_sync, mocker, ["2026-06-14 10:00:00", "2026-06-15 10:00:00"],
                            tenia=["2026-02-01 10:00:00"]) == ["2026-02-01 10:00:00", "2026-06-15 10:00:00"]


def decidir(c, version, valor="Rechazado"):
    f = c.f
    return c.acc._sync_in_decision_documento(c.acc, REL, {
        "documento_id": DOC, "version": version, "comentarios": [],
        "aprobacion": {f["aprobacion_decision"]: opt(valor), f["aprobacion_motivo"]: "Está borroso",
                       # Se intenta decidir a nombre de otro cliente: se ignora.
                       f["aprobacion_cliente_id"]: OTRO_CLIENTE}})


@pytest.mark.unit
@pytest.mark.target("_sync_in_decision_documento")
def test_la_decision_solo_cuenta_para_el_cliente_que_la_manda(cuenta_sync):
    """
    El rechazo llega con su motivo y no toca lo que decidió otro cliente. Si falla,
    un cliente puede aprobar o rechazar a nombre de otro.
    """
    f = cuenta_sync.f
    cuenta_sync.doc = documento_sync(cuenta_sync, aprobaciones=[
        {f["aprobacion_cliente_id"]: CLIENTE, f["aprobacion_decision"]: opt("Pendiente")},
        {f["aprobacion_cliente_id"]: OTRO_CLIENTE, f["aprobacion_decision"]: opt("Aprobado")}])
    decidir(cuenta_sync, version=1)
    por_cliente = {x[f["aprobacion_cliente_id"]]: x[f["aprobacion_decision"]]
                   for x in cuenta_sync.guardado[f["aprobaciones"]]}
    assert por_cliente == {CLIENTE: opt("Rechazado"), OTRO_CLIENTE: opt("Aprobado")}
    assert cuenta_sync.guardado[f["versiones"]][-1][f["version_motivo_rechazo"]] == "Está borroso"


@pytest.mark.unit
@pytest.mark.target("_sync_in_decision_documento")
def test_no_entra_la_decision_de_una_version_anterior(cuenta_sync):
    """
    El cliente revisó la v1 mientras el contratista subía la v2. Si falla, la
    versión nueva queda decidida sin que nadie la viera.
    """
    cuenta_sync.doc = documento_sync(cuenta_sync, "Pendiente", versiones=2)
    with pytest.raises(Exception) as exc:
        decidir(cuenta_sync, version=1, valor="Aprobado")
    assert "versión anterior" in mensaje(exc)
    assert cuenta_sync.guardado is None


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento")
def test_quien_manda_un_documento_no_espera_el_recalculo(cuenta_sync):
    """Con 14 contratos tardaba más de un minuto y detenía lo que iba para otros clientes."""
    recibir(cuenta_sync, documento_sync(cuenta_sync))
    cuenta_sync.acc.fondo.assert_called_once_with((cuenta_sync.acc.sync_recalcular, (CONTRATISTA, CLIENTE), {}))
    cuenta_sync.acc._doc_recalcular.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("_doc_decidido")
def test_aprobar_manda_la_decision_y_luego_recalcula(cuenta_sync, mocker):
    """El recálculo pasaba de 60 s: salía error y la decisión llegaba tarde."""
    acc = cuenta_sync.acc
    mocker.patch.object(acc, "_ctr_find", return_value=[{"_id": REL}])
    conexion = mocker.patch.object(acc, "sync_conexion", return_value={"_id": "con"})
    acc._doc_decidido(DOC, CONTRATISTA, CLIENTE)
    acc.fondo.assert_called_once_with((acc.sync_decision_documento, (DOC,), {}),
                                      (acc.sync_recalcular, (CONTRATISTA, CLIENTE), {}))
    acc._doc_recalcular.assert_not_called()
    # En la misma cuenta no hay a quién avisar y es rápido: se recalcula ahí mismo.
    conexion.return_value = None
    acc._doc_decidido(DOC, CONTRATISTA, CLIENTE)
    acc._doc_recalcular.assert_called_once_with(CONTRATISTA, {CLIENTE})
