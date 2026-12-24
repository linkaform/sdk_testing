# coding: utf-8

"""Contratistas: acceso en caseta de empleados de contratista con el QR del
empleado (demo United Brands, 2026-12-18). Back: contratistas_acceso.py.

Regla: entra solo si está activo, sin veto, sin suspensión, con un contrato
vigente y con sus requerimientos **limitantes** al día, calculados en el
momento (no con el estado guardado).

Unitarios de la sección que no están en test_unit_cases.py (máximo 10, ya 10):
se corren a mano.
"""

import pytest

from ..data.contratistas_data import CLIENTE, CONTRATISTA, OTRO_CLIENTE, REQUERIMIENTO_ID
from .test_unit_cases import hoy_fijo

pytestmark = pytest.mark.back("sanic")

EMPLEADO_ID = "6900000000000000000000e9"
CONTRATO_ID = "6900000000000000000000d9"
REQ_NO_LIMITANTE_ID = "6900000000000000000000f9"
CONTRATOS_FORM, CUMPLIMIENTO_FORM = 9001, 9002
PROPIA_ID = CLIENTE  # la cuenta de la caseta es el cliente de sus contratos
UNICO = {"clave": "unico", "inicio": "2026-01-01", "fin": "2026-12-31", "vence": "2026-01-01"}


def opt(valor):
    """lkf_addons de Sanic no existe en el contenedor de addons: se importa al usarlo."""
    from lkf_addons.accesos.contratistas_contratos import opt as _opt
    return _opt(valor)


def _en(valor, ruta):
    """Valores en `ruta` como los lee Mongo: entra a cada elemento de un grupo repetitivo."""
    if not ruta:
        return valor if isinstance(valor, list) else [valor]
    if isinstance(valor, list):
        return [x for v in valor for x in _en(v, ruta)]
    clave, _, resto = ruta.partition(".")
    return _en(valor[clave], resto) if isinstance(valor, dict) and clave in valor else []


def _coincide(registro, match):
    """Igualdad por campo, como el find de Mongo. Un operador ($in...) no se simula: falla."""
    assert not any(isinstance(v, dict) for v in (match or {}).values()), match
    return all(esperado in _en(registro, ruta) for ruta, esperado in (match or {}).items())


def fila(req_id=REQUERIMIENTO_ID, nombre="INE", limitante=True):
    return {"periodo": UNICO, "limitante": limitante, "contrato": {"id": CONTRATO_ID},
            "requerimiento": {"id": req_id, "nombre": nombre},
            "sujeto": {"tipo": "Persona", "empresa": {"id": CONTRATISTA}, "empleado": {"id": EMPLEADO_ID}}}


def documento(acc, decision=None, vigencia_fin=None, req_id=REQUERIMIENTO_ID):
    """Documento del empleado compartido con CLIENTE, con su decisión."""
    f = acc.ctr_f["documentos_de_cumplimiento"]
    a = {f["requerimiento_id"]: req_id, f["dueno_empleado_id"]: EMPLEADO_ID,
         f["compartido_con"]: [{f["compartido_con_id"]: CLIENTE}],
         f["aprobaciones"]: [{f["aprobacion_cliente_id"]: CLIENTE, f["aprobacion_decision"]: decision}]
         if decision else []}
    if vigencia_fin:
        a[f["vigencia_fin"]] = vigencia_fin
    return {"_id": "doc", "answers": a}


def contrato(acc, inicio="2026-01-01", fin="2026-12-31", estatus_manual=None, cliente=CLIENTE):
    f = acc.ctr_f["contratos_de_servicio"]
    a = {f["folio"]: "C-0001", f["inicio"]: inicio, f["fin"]: fin, f["cliente_id"]: cliente,
         f["empleados"]: [{f["empleado_id"]: EMPLEADO_ID}]}
    if estatus_manual:
        a[f["estatus_manual"]] = opt(estatus_manual)
    return {"_id": CONTRATO_ID, "answers": a}


def guardada(acc, **campos):
    """Fila de cumplimiento guardada del empleado en el contrato."""
    f = acc.ctr_f["cumplimiento_de_requerimientos"]
    a = {f["contrato_id"]: CONTRATO_ID, f["sujeto_empleado_id"]: EMPLEADO_ID,
         f["requerimiento_id"]: REQUERIMIENTO_ID, f["periodo_clave"]: "unico"}
    return {"answers": {**a, **{f[k]: v for k, v in campos.items()}}}


def guardia(acc, mocker):
    """`user` es una propiedad (usuario del request): se mockea en la clase."""
    mocker.patch.object(type(acc), "user", new_callable=mocker.PropertyMock,
                        return_value={"name": "Cuenta Caseta", "email": "g@x.com"})
    # El nombre sale del catálogo de empleados, no de la cuenta (como "Reporta" en incidencias).
    mocker.patch.object(acc, "_reporta_sesion", return_value="Guardia Pérez")


def preparar(acc, mocker, contratos, filas=(), docs=(), guardadas=(), empleado=None):
    """Mockea la cuenta: empleado, contratos, filas que pide el motor, docs y filas guardadas."""
    hoy_fijo(acc, mocker)  # 2026-06-15
    mocker.patch.object(acc, "CONTRATOS_FORM", CONTRATOS_FORM, create=True)
    mocker.patch.object(acc, "CUMPLIMIENTO_FORM", CUMPLIMIENTO_FORM, create=True)
    mocker.patch.object(acc, "_acc_empleado", return_value={"_id": EMPLEADO_ID, "answers": {}})
    mocker.patch.object(acc, "emp_out", return_value={
        "id": EMPLEADO_ID, "nombre": "Juan Pérez", "folio": "E-0001", "estatus": "Activo", "vetado": None,
        "empresa": {"id": CONTRATISTA, "razon_social": "Contratista"}, **(empleado or {})})
    mocker.patch.object(acc, "suspension_empleado", return_value=None)
    mocker.patch.object(acc, "_acc_propia_id", return_value=PROPIA_ID)
    mocker.patch.object(acc, "_cum_filas_contrato", return_value=list(filas))
    mocker.patch.object(acc, "_cum_documentos", return_value=list(docs))
    tablas = {CONTRATOS_FORM: list(contratos), CUMPLIMIENTO_FORM: list(guardadas)}
    # Respeta el match: si el back deja de filtrar (p. ej. por cliente), el test lo ve.
    mocker.patch.object(acc, "_ctr_find", side_effect=lambda form_id, match=None, *a, **k: [
        r for r in tablas.get(form_id, []) if _coincide(r, match)])


def evaluar_con_documento(acc, mocker, decision=None, vigencia_fin=None):
    """
    La demo de acceso: un empleado con contrato vigente y un requerimiento
    limitante (INE). Regresa (permitido, motivos); sin decisión no hay
    documento. El motivo sale con el nombre del requerimiento para que el
    guardia lo lea. Si estos casos fallan, la caseta deja pasar a alguien sin
    su documentación o rechaza a quien la tiene.
    """
    docs = [documento(acc, opt(decision), vigencia_fin)] if decision else []
    preparar(acc, mocker, [contrato(acc)], filas=[fila()], docs=docs)
    ev = acc.empleado_puede_entrar(EMPLEADO_ID)
    return ev["permitido"], ev["motivos"]


@pytest.mark.unit
@pytest.mark.target("empleado_puede_entrar")
def test_no_entra_si_no_ha_subido_su_documento(accesos_no_api, mocker):
    """Sin documento no entra."""
    assert evaluar_con_documento(accesos_no_api, mocker) == (False, ["INE: Por subir"])


@pytest.mark.unit
@pytest.mark.target("empleado_puede_entrar")
def test_entra_con_su_documento_aprobado_y_vigente(accesos_no_api, mocker):
    """Es el único caso que entra."""
    assert evaluar_con_documento(accesos_no_api, mocker, "Aprobado", "2026-12-31") == (True, [])


@pytest.mark.unit
@pytest.mark.target("empleado_puede_entrar")
def test_no_entra_con_su_documento_vencido_ayer(accesos_no_api, mocker):
    """Aunque el cliente lo haya aprobado."""
    assert evaluar_con_documento(accesos_no_api, mocker, "Aprobado", "2026-06-14") == (
        False, ["INE: Vencido (vigencia 2026-06-14)"])


@pytest.mark.unit
@pytest.mark.target("empleado_puede_entrar")
def test_no_entra_con_su_documento_rechazado(accesos_no_api, mocker):
    """Un documento rechazado no cuenta como entregado."""
    assert evaluar_con_documento(accesos_no_api, mocker, "Rechazado") == (False, ["INE: Rechazado"])


@pytest.mark.unit
@pytest.mark.target("empleado_puede_entrar")
def test_no_entra_con_su_documento_sin_revisar(accesos_no_api, mocker):
    """Subirlo no basta: el cliente tiene que aprobarlo."""
    assert evaluar_con_documento(accesos_no_api, mocker, "Pendiente") == (False, ["INE: Por revisar"])


@pytest.mark.unit
@pytest.mark.target("empleado_puede_entrar")
def test_el_vencido_se_calcula_al_momento_aunque_la_fila_guardada_diga_cumplido(accesos_no_api, mocker):
    """
    El estado guardado de la fila solo se recalcula al guardar un contrato o
    un documento: un documento que venció ayer sigue "Cumplido" en la forma.
    La caseta no lee ese estado, lo calcula con la vigencia del documento.
    Si falla, un empleado con el documento vencido entra hasta el próximo
    recálculo.
    """
    acc = accesos_no_api
    preparar(acc, mocker, [contrato(acc)], filas=[fila()],
             docs=[documento(acc, opt("Aprobado"), "2026-06-14")], guardadas=[guardada(acc, estado=opt("Cumplido"))])

    ev = acc.empleado_puede_entrar(EMPLEADO_ID)

    assert ev["permitido"] is False
    assert ev["motivos"] == ["INE: Vencido (vigencia 2026-06-14)"]


@pytest.mark.unit
@pytest.mark.target("empleado_puede_entrar")
def test_solo_bloquean_los_limitantes_y_el_estado_manual_gana(accesos_no_api, mocker):
    """
    Decisión de Paco (12-14): solo los requerimientos marcados como Limitante
    impiden la entrada; uno no limitante pendiente no la bloquea. Si el
    cliente fijó a mano "No aplica" en la fila, ese estado gana sobre el
    calculado. Si falla, la caseta bloquea por documentos que el cliente no
    marcó como limitantes o ignora su decisión manual.
    """
    acc = accesos_no_api
    filas = [fila(), fila(REQ_NO_LIMITANTE_ID, "Curso", limitante=False)]
    preparar(acc, mocker, [contrato(acc)], filas=filas, guardadas=[guardada(acc, estado_manual=opt("No aplica"))])

    ev = acc.empleado_puede_entrar(EMPLEADO_ID)

    assert ev["permitido"] is True, ev["motivos"]


def evaluar_con_documentos_al_dia(acc, mocker, contratos, empleado=None, suspendido_hasta=None):
    """
    Un empleado sin documentos pendientes. Regresa (permitido, motivos). Si
    estos casos fallan, la caseta ignora sanciones y contratos, o deja entrar
    a un contratista a la caseta de cualquier cliente.
    """
    preparar(acc, mocker, contratos, empleado=empleado)
    acc.suspension_empleado.return_value = suspendido_hasta
    ev = acc.empleado_puede_entrar(EMPLEADO_ID)
    return ev["permitido"], ev["motivos"]


@pytest.mark.unit
@pytest.mark.target("empleado_puede_entrar")
def test_no_entra_un_empleado_vetado(accesos_no_api, mocker):
    """El guardia ve el motivo del veto."""
    acc = accesos_no_api
    assert evaluar_con_documentos_al_dia(acc, mocker, [contrato(acc)], empleado={"vetado": {"motivo": "Robo"}}) == (
        False, ["Empleado vetado: Robo."])


@pytest.mark.unit
@pytest.mark.target("empleado_puede_entrar")
def test_no_entra_un_empleado_desactivado(accesos_no_api, mocker):
    """El contratista lo dio de baja."""
    acc = accesos_no_api
    assert evaluar_con_documentos_al_dia(acc, mocker, [contrato(acc)], empleado={"estatus": "Inactivo"}) == (
        False, ["Empleado desactivado."])


@pytest.mark.unit
@pytest.mark.target("empleado_puede_entrar")
def test_no_entra_un_empleado_suspendido(accesos_no_api, mocker):
    """Tiene una sanción de días sin acceso vigente."""
    acc = accesos_no_api
    assert evaluar_con_documentos_al_dia(acc, mocker, [contrato(acc)], suspendido_hasta="2026-06-20") == (
        False, ["Suspendido sin acceso hasta 2026-06-20."])


@pytest.mark.unit
@pytest.mark.target("empleado_puede_entrar")
def test_no_entra_un_empleado_sin_contrato(accesos_no_api, mocker):
    """No está en ningún contrato."""
    assert evaluar_con_documentos_al_dia(accesos_no_api, mocker, []) == (
        False, ["Sin contrato vigente con esta empresa."])


@pytest.mark.unit
@pytest.mark.target("empleado_puede_entrar")
def test_no_entra_un_empleado_con_el_contrato_terminado(accesos_no_api, mocker):
    """El contrato terminó el 31 de mayo."""
    acc = accesos_no_api
    assert evaluar_con_documentos_al_dia(acc, mocker, [contrato(acc, fin="2026-05-31")]) == (
        False, ["Sin contrato vigente con esta empresa."])


@pytest.mark.unit
@pytest.mark.target("empleado_puede_entrar")
def test_no_entra_un_empleado_con_el_contrato_pausado(accesos_no_api, mocker):
    """El motivo dice que está pausado, no que no hay contrato."""
    acc = accesos_no_api
    assert evaluar_con_documentos_al_dia(acc, mocker, [contrato(acc, estatus_manual="Pausado")]) == (
        False, ["Contrato pausado."])


@pytest.mark.unit
@pytest.mark.target("empleado_puede_entrar")
def test_no_entra_un_empleado_con_el_contrato_sin_aceptar(accesos_no_api, mocker):
    """Pendiente: el contratista aún no lo acepta."""
    acc = accesos_no_api
    assert evaluar_con_documentos_al_dia(acc, mocker, [contrato(acc, estatus_manual="Pendiente")]) == (
        False, ["Sin contrato vigente con esta empresa."])


@pytest.mark.unit
@pytest.mark.target("empleado_puede_entrar")
def test_no_entra_un_empleado_con_contrato_de_otro_cliente(accesos_no_api, mocker):
    """Un contrato vigente con otro cliente no cuenta en esta caseta."""
    acc = accesos_no_api
    assert evaluar_con_documentos_al_dia(acc, mocker, [contrato(acc, cliente=OTRO_CLIENTE)]) == (
        False, ["Sin contrato vigente con esta empresa."])


@pytest.mark.unit
@pytest.mark.target("empleado_puede_entrar")
def test_un_empleado_propio_no_se_evalua_como_contratista(accesos_no_api, mocker):
    """
    El QR de un empleado de la empresa propia (sin empresa_id) no pasa por
    esta regla: su entrada es el check-in de personal. Si falla, la caseta
    evalúa contratos y documentos de contratistas a los empleados propios.
    """
    acc = accesos_no_api
    for empresa in (None, {"id": PROPIA_ID, "razon_social": "Propia"}):
        preparar(acc, mocker, [], empleado={"empresa": empresa})

        ev = acc.empleado_puede_entrar(EMPLEADO_ID)

        assert ev["es_contratista"] is False and ev["permitido"] is False, empresa


# --------------------------------------------------------- registrar en caseta


@pytest.mark.unit
@pytest.mark.target("acceso_empleado")
def test_la_entrada_solo_se_registra_si_puede_entrar_y_avisa_si_la_bitacora_falla(accesos_no_api, mocker):
    """
    acceso_empleado vuelve a evaluar en el back: denegado responde 403 y no
    escribe la bitácora; permitido escribe la entrada con codigo_qr = id del
    empleado. Si LinkaForm rechaza el registro, lanza error en lugar de dar
    "Ingreso Exitoso" sin bitácora. Si falla, la caseta deja entrar saltándose
    la regla o reporta entradas que no quedaron registradas.
    """
    from .test_unit_cases import mensaje

    acc = accesos_no_api
    preparar(acc, mocker, [contrato(acc)], filas=[fila()])  # INE sin documento
    mocker.patch.object(acc, "validate_access_pass_location", return_value=False)
    do_access = mocker.patch.object(acc, "_do_access", return_value={"status_code": 201, "json": {"id": "b"}})

    with pytest.raises(Exception) as exc:
        acc.acceso_empleado(EMPLEADO_ID, "Planta", "Caseta")
    assert "INE: Por subir" in mensaje(exc)
    do_access.assert_not_called()

    acc._cum_documentos.return_value = [documento(acc, opt("Aprobado"), "2026-12-31")]
    acc.acceso_empleado(EMPLEADO_ID, "Planta", "Caseta")
    assert do_access.call_args.args[0]["_id"] == EMPLEADO_ID

    do_access.return_value = {"status_code": 400, "json": {"error": "campo requerido"}}
    with pytest.raises(Exception) as exc:
        acc.acceso_empleado(EMPLEADO_ID, "Planta", "Caseta")
    assert "bitácora" in mensaje(exc)


def revisar_autorizacion_del_guardia(acc, mocker, docs, pendiente):
    """
    2612-1864 (Pato): el chofer trae la licencia vencida pero tiene que entrar.
    Si lo único que falta son documentos, el guardia puede autorizar la
    entrada con un motivo obligatorio. En la Bitácora queda un comentario con
    quién autorizó, el motivo y los documentos pendientes. Si falla, el guardia
    no puede dejar pasar a nadie o entra sin rastro de quién lo autorizó.
    """
    from .test_unit_cases import mensaje

    preparar(acc, mocker, [contrato(acc)], filas=[fila()], docs=docs)
    guardia(acc, mocker)
    mocker.patch.object(acc, "validate_access_pass_location", return_value=False)
    do_access = mocker.patch.object(acc, "_do_access", return_value={"status_code": 201, "json": {"id": "b"}})

    ev = acc.empleado_puede_entrar(EMPLEADO_ID)
    assert ev["permitido"] is False and ev["autorizable"] is True
    assert ev["motivos_documentos"] == [pendiente] and ev["motivos_bloqueantes"] == []

    with pytest.raises(Exception) as exc:
        acc.acceso_empleado(EMPLEADO_ID, "Planta", "Caseta", autorizar=True, motivo_autorizacion="  ")
    assert "motivo" in mensaje(exc)
    do_access.assert_not_called()

    acc.acceso_empleado(EMPLEADO_ID, "Planta", "Caseta", autorizar=True, motivo_autorizacion="Viene a descargar")
    comentario = do_access.call_args.args[3]["comentario_acceso"][0]
    assert comentario["tipo_de_comentario"] == "entrada"
    assert comentario["comentario_pase"] == (
        f"Autorizado bajo responsabilidad de Guardia Pérez. Motivo: Viene a descargar. Pendientes: {pendiente}")


@pytest.mark.unit
@pytest.mark.target("acceso_empleado")
def test_el_guardia_autoriza_con_motivo_si_falta_un_documento(accesos_no_api, mocker):
    """2612-1864: no ha subido su INE."""
    revisar_autorizacion_del_guardia(accesos_no_api, mocker, [], "INE: Por subir")


@pytest.mark.unit
@pytest.mark.target("acceso_empleado")
def test_el_guardia_autoriza_con_motivo_si_un_documento_ya_vencio(accesos_no_api, mocker):
    """2612-1864: el caso del chofer con la licencia vencida."""
    vencido = documento(accesos_no_api, opt("Aprobado"), "2026-06-14")
    revisar_autorizacion_del_guardia(accesos_no_api, mocker, [vencido], "INE: Vencido (vigencia 2026-06-14)")


def revisar_que_no_se_puede_autorizar(acc, mocker, bloqueante, contratos, empleado=None, suspendido_hasta=None):
    """
    Decisión de Paco (12-16): la autorización del guardia solo salta
    documentos. Un empleado vetado, desactivado, suspendido o sin contrato
    vigente no entra aunque el guardia autorice y escriba un motivo, aunque
    además le falten documentos. Si falla, el guardia puede saltarse una
    sanción o dejar entrar a alguien sin contrato.
    """
    from .test_unit_cases import mensaje

    preparar(acc, mocker, contratos, filas=[fila()], empleado=empleado)  # además, INE sin documento
    acc.suspension_empleado.return_value = suspendido_hasta
    guardia(acc, mocker)
    do_access = mocker.patch.object(acc, "_do_access", return_value={"status_code": 201, "json": {"id": "b"}})

    ev = acc.empleado_puede_entrar(EMPLEADO_ID)
    assert ev["autorizable"] is False and ev["motivos_bloqueantes"] == [bloqueante]

    with pytest.raises(Exception) as exc:
        acc.acceso_empleado(EMPLEADO_ID, "Planta", "Caseta", autorizar=True, motivo_autorizacion="Urge")
    assert bloqueante in mensaje(exc)
    do_access.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("acceso_empleado")
def test_el_guardia_no_puede_autorizar_a_un_vetado(accesos_no_api, mocker):
    """El veto gana a la autorización."""
    acc = accesos_no_api
    revisar_que_no_se_puede_autorizar(acc, mocker, "Empleado vetado: Robo.", [contrato(acc)],
                                      empleado={"vetado": {"motivo": "Robo"}})


@pytest.mark.unit
@pytest.mark.target("acceso_empleado")
def test_el_guardia_no_puede_autorizar_a_un_desactivado(accesos_no_api, mocker):
    """La baja gana a la autorización."""
    acc = accesos_no_api
    revisar_que_no_se_puede_autorizar(acc, mocker, "Empleado desactivado.", [contrato(acc)],
                                      empleado={"estatus": "Inactivo"})


@pytest.mark.unit
@pytest.mark.target("acceso_empleado")
def test_el_guardia_no_puede_autorizar_a_un_suspendido(accesos_no_api, mocker):
    """La sanción gana a la autorización."""
    acc = accesos_no_api
    revisar_que_no_se_puede_autorizar(acc, mocker, "Suspendido sin acceso hasta 2026-06-20.", [contrato(acc)],
                                      suspendido_hasta="2026-06-20")


@pytest.mark.unit
@pytest.mark.target("acceso_empleado")
def test_el_guardia_no_puede_autorizar_a_alguien_sin_contrato(accesos_no_api, mocker):
    """Sin contrato vigente no hay nada que autorizar."""
    revisar_que_no_se_puede_autorizar(accesos_no_api, mocker, "Sin contrato vigente con esta empresa.", [])


@pytest.mark.unit
@pytest.mark.target("buscar_qr_caseta")
def test_buscar_qr_distingue_pase_de_empleado_y_entrada_de_salida(accesos_no_api, mocker):
    """
    La caseta pregunta primero si el QR es de un empleado: si no lo es, sigue
    el flujo de pases. Si lo es, toca Salida cuando su último movimiento fue
    una entrada. Si falla, los pases de visitante dejan de leerse o el guardia
    no puede registrar la salida.
    """
    acc = accesos_no_api
    preparar(acc, mocker, [contrato(acc)])
    moves = mocker.patch.object(acc, "get_list_last_user_move", return_value=[])

    assert acc.buscar_qr_caseta(EMPLEADO_ID)["tipo_movimiento"] == "Entrada"
    moves.return_value = [{"status_visita": "entrada"}]
    assert acc.buscar_qr_caseta(EMPLEADO_ID)["tipo_movimiento"] == "Salida"

    acc._acc_empleado.return_value = None
    assert acc.buscar_qr_caseta("pase") == {"es_empleado": False}


@pytest.mark.unit
@pytest.mark.target("buscar_qr_caseta")
def test_el_qr_del_empleado_lleva_prefijo_y_la_caseta_lo_entiende_con_o_sin_el(accesos_no_api, mocker):
    """
    El QR del empleado lleva "EMP:" para que la caseta lo distinga de un pase
    sin preguntar a los dos backends (antes salía un 400 del legacy en cada
    escaneo). El back acepta el QR con prefijo y el id tecleado a mano, y
    registra en la bitácora el id sin prefijo. Si falla, la caseta no
    encuentra al empleado o la salida no empata con su entrada.
    """
    from lkf_addons.accesos.contratistas_qr import id_de_qr, qr_firmado

    assert qr_firmado(EMPLEADO_ID, "llave").startswith(f"EMP:{EMPLEADO_ID.upper()}.")
    assert id_de_qr(qr_firmado(EMPLEADO_ID, "llave")) == EMPLEADO_ID
    assert id_de_qr(f"EMP:{EMPLEADO_ID}") == id_de_qr(f"emp:{EMPLEADO_ID} ") == id_de_qr(EMPLEADO_ID) == EMPLEADO_ID

    acc = accesos_no_api
    preparar(acc, mocker, [contrato(acc)])
    mocker.patch.object(acc, "get_list_last_user_move", return_value=[])
    assert acc.buscar_qr_caseta(f"EMP:{EMPLEADO_ID}")["es_empleado"] is True
    acc._acc_empleado.assert_called_with(EMPLEADO_ID)
    do_out = mocker.patch.object(acc, "do_out", return_value={"status_code": 202})
    acc.salida_empleado(f"EMP:{EMPLEADO_ID}", "Planta", "Caseta")
    do_out.assert_called_once_with(EMPLEADO_ID, "Planta", "Caseta")


@pytest.mark.unit
@pytest.mark.target("buscar_qr_caseta")
def test_la_caseta_muestra_ultimos_accesos_documentos_y_equipos_del_contratista(accesos_no_api, mocker):
    """
    2612-1869: la caseta usa con el contratista la misma pantalla que con los
    visitantes. Además del estatus, el QR regresa sus últimos accesos, sus
    documentos (requerimiento, estatus y vigencia) y, por contrato, la
    vigencia y los equipos autorizados. Un documento por requerimiento (el
    más reciente) y, si la lista de documentos falla, la caseta sigue sin
    ella. Si falla, el guardia no ve esos datos o no puede leer el QR.
    """
    acc = accesos_no_api
    fc = acc.ctr_f["contratos_de_servicio"]
    c = contrato(acc)
    c["answers"][fc["equipos"]] = [{fc["equipo_id"]: "eq1", fc["equipo"]: "Taladro Bosch",
                                    fc["equipo_clase"]: opt("Herramienta"), fc["equipo_cantidad"]: 2}]
    preparar(acc, mocker, [c])
    mocker.patch.object(acc, "get_list_last_user_move", return_value=[
        {"folio": "B-1", "checkin_date": "2026-06-14 08:02:00", "checkout_date": "2026-06-14 17:40:00",
         "duration": "9 h", "status_visita": "salida"}])
    mocker.patch.object(acc, "DOCUMENTOS_FORM", 9003, create=True)
    lista = mocker.patch.object(acc, "list_documentos", return_value={"items": [
        {"id": "d1", "nombre": "ine.pdf", "requerimiento": {"id": "r1", "nombre": "INE"},
         "estatus": "Aceptado", "vigencia_fin": "2027-01-31"},
        {"id": "d0", "nombre": "ine_viejo.pdf", "requerimiento": {"id": "r1", "nombre": "INE"},
         "estatus": "Vencido", "vigencia_fin": "2026-01-31"}]})

    out = acc.buscar_qr_caseta(EMPLEADO_ID)

    assert out["ultimos_accesos"] == [{"folio": "B-1", "entrada": "2026-06-14 08:02:00",
                                       "salida": "2026-06-14 17:40:00", "duracion": "9 h", "estatus": "salida"}]
    assert out["documentos"] == [{"id": "d1", "nombre": "INE", "estatus": "Aceptado", "vigencia_fin": "2027-01-31"}]
    assert lista.call_args.kwargs["empleado_id"] == EMPLEADO_ID
    assert out["contratos"][0]["fin"] == "2026-12-31"
    assert out["contratos"][0]["equipos"] == [{"id": "eq1", "nombre": "Taladro Bosch", "clase": "Herramienta",
                                               "cantidad": 2, "activos": []}]

    lista.side_effect = Exception("sin empresa propia")
    out = acc.buscar_qr_caseta(EMPLEADO_ID)
    assert out["documentos"] == [] and out["es_empleado"] is True
