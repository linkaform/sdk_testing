# coding: utf-8

"""Contratistas: QR temporal del empleado (2612-1868).

El QR lleva quién es y cuándo se generó, firmado por la cuenta del contratista;
la caseta del cliente rechaza uno viejo. Back: contratistas_qr.py. Se corren a
mano (no están en test_unit_cases.py).
"""

import pytest

pytestmark = pytest.mark.back("sanic")

EMP = "6900000000000000000000e9"
OTRO = "6900000000000000000000e8"
MIA, SUYA = "apikey-del-cliente", "apikey-del-contratista"
AHORA = 1_800_000_000
HORA = 3600


@pytest.fixture
def caseta(accesos_no_api, mocker):
    """La caseta del cliente, con vigencia de 24 h y un contratista conectado."""
    acc = accesos_no_api
    mocker.patch("lkf_addons.accesos.contratistas_qr.time.time", return_value=AHORA)
    mocker.patch.object(acc, "settings", mocker.Mock(config={"APIKEY": MIA}))
    mocker.patch.object(acc, "get_vigencia_qr", return_value={"horas": 24})
    mocker.patch.object(acc, "_qr_conexion_de", return_value={"_id": "con1"})
    from lkf_addons.accesos.contratistas_qr import llave_publica

    mocker.patch.object(acc, "sync_llamar", return_value={"qr_llave": llave_publica(SUYA)})
    acc.guardadas = {}
    acc.__dict__["_qr_cr_llaves"] = mocker.Mock(
        find_one=lambda q: acc.guardadas.get(q["_id"]),
        delete_one=lambda q: acc.guardadas.pop(q["_id"], None),
        replace_one=lambda q, d, upsert: acc.guardadas.update({q["_id"]: d}))
    mocker.patch.object(acc, "get_list_last_user_move", return_value=[])
    mocker.patch.object(acc, "_acc_empleado", return_value={"answers": {}})
    mocker.patch.object(acc, "_acc_documentos_caseta", return_value=[])
    mocker.patch.object(acc, "empleado_puede_entrar", return_value={
        "es_contratista": True, "permitido": True, "autorizable": False, "motivos": [], "motivos_bloqueantes": []})
    return acc


def generado(hace_horas=0, llave=SUYA, empleado=EMP):
    from lkf_addons.accesos.contratistas_qr import qr_firmado

    return qr_firmado(empleado, llave, AHORA - hace_horas * HORA)


def motivos(acc, qr):
    """
    Lo que ve el guardia al leer el QR: lista vacía si entra. Si falla de
    menos, el QR se puede pasar a otra persona; si falla de más, la gente se
    queda afuera.
    """
    ev = acc.buscar_qr_caseta(qr)
    assert ev["permitido"] is not bool(ev["motivos"])
    assert not ev["autorizable"], "Un QR rechazado no lo autoriza el guardia"
    return ev["motivos"]


@pytest.mark.unit
@pytest.mark.target("buscar_qr_caseta")
def test_entra_con_un_qr_de_hace_unas_horas(caseta):
    """Dentro de su ventana de 24 h."""
    assert motivos(caseta, generado(23)) == []


@pytest.mark.unit
@pytest.mark.target("buscar_qr_caseta")
def test_un_qr_de_ayer_sale_rechazado(caseta):
    """El criterio de la tarea."""
    assert "ya venció" in motivos(caseta, generado(25))[0]


@pytest.mark.unit
@pytest.mark.target("buscar_qr_caseta")
def test_el_qr_fijo_de_antes_ya_no_sirve(caseta):
    """Ni tecleando el id a mano."""
    assert "fijo" in motivos(caseta, f"EMP:{EMP}")[0]
    assert "fijo" in motivos(caseta, EMP)[0]


@pytest.mark.unit
@pytest.mark.target("firma_valida")
def test_un_qr_alterado_no_pasa(caseta):
    """Cambiarle la hora o el empleado a un QR viejo rompe la firma."""
    _, _, firma = generado(48).split(".")
    _, hoy, _ = generado(0).split(".")
    assert "no es válido" in motivos(caseta, f"EMP:{EMP.upper()}.{hoy}.{firma}")[0]
    _, hora, firma = generado(0, empleado=OTRO).split(".")
    assert "no es válido" in motivos(caseta, f"EMP:{EMP.upper()}.{hora}.{firma}")[0]


@pytest.mark.unit
@pytest.mark.target("buscar_qr_caseta")
def test_un_qr_de_otra_cuenta_no_pasa(caseta):
    """Firmado por alguien que no es el contratista de ese empleado."""
    assert "no es válido" in motivos(caseta, generado(0, llave="otra-cuenta"))[0]


@pytest.mark.unit
@pytest.mark.target("buscar_qr_caseta")
def test_un_qr_con_fecha_futura_no_pasa(caseta):
    """Con un reloj adelantado un QR duraría para siempre; unos minutos sí se toleran."""
    assert "no es válido" in motivos(caseta, generado(-2))[0]
    assert motivos(caseta, generado(-0.05)) == []


@pytest.mark.unit
@pytest.mark.target("_qr_firma_valida")
def test_la_llave_del_contratista_se_pide_una_sola_vez(caseta):
    """Preguntar en cada lectura haría esperar a la fila de la caseta."""
    assert motivos(caseta, generado(0)) == motivos(caseta, generado(1)) == []
    motivos(caseta, generado(0, llave="otra-cuenta"))
    assert caseta.sync_llamar.call_count == 1


@pytest.mark.unit
@pytest.mark.target("_qr_firma_valida")
def test_si_el_contratista_cambio_su_apikey_se_pide_la_llave_nueva(caseta):
    """Con la llave guardada vieja nadie de esa empresa podría entrar."""
    from lkf_addons.accesos.contratistas_qr import llave_publica

    caseta.guardadas["con1"] = {"llave": llave_publica("apikey-vieja"), "leida": AHORA - 2 * HORA}
    assert motivos(caseta, generado(0)) == []


@pytest.mark.unit
@pytest.mark.target("_qr_motivo_rechazo")
def test_si_no_se_puede_comprobar_se_dice_y_no_entra(caseta):
    """Primera lectura con la cuenta del contratista caída."""
    caseta.sync_llamar.side_effect = Exception("no respondió")
    assert "No se pudo comprobar" in motivos(caseta, generado(0))[0]


@pytest.mark.unit
@pytest.mark.target("_qr_firma_valida")
def test_una_llave_que_el_contratista_cambio_deja_de_servir_al_dia(caseta):
    """Si le robaron la APIKEY y la cambió, los QR de la vieja no siguen entrando."""
    from lkf_addons.accesos.contratistas_qr import llave_publica

    robada = {"llave": llave_publica("apikey-robada"), "leida": AHORA - 25 * HORA}
    caseta.guardadas["con1"] = robada
    motivos(caseta, generado(0, llave="apikey-robada"))  # la renueva aparte, sin frenar la fila
    caseta.__dict__["_qr_pedidos"]["con1"]["hilo"].join(5)
    assert "no es válido" in motivos(caseta, generado(0, llave="apikey-robada"))[0]


@pytest.mark.unit
@pytest.mark.target("_qr_firma_valida")
def test_con_la_cuenta_del_contratista_caida_vale_la_llave_guardada(caseta):
    """Aunque ya tocara volver a pedirla: la caseta no se detiene."""
    from lkf_addons.accesos.contratistas_qr import llave_publica

    caseta.guardadas["con1"] = {"llave": llave_publica(SUYA), "leida": AHORA - 25 * HORA}
    caseta.sync_llamar.side_effect = Exception("no respondió")
    assert motivos(caseta, generado(0)) == []


@pytest.mark.unit
@pytest.mark.target("_qr_guardar_llave")
def test_si_el_contratista_quita_el_acceso_su_llave_deja_de_valer(caseta):
    """Los días de gracia son para una cuenta que no responde, no para una que nos rechaza."""
    from lkf_addons.accesos.contratistas_qr import llave_publica
    from lkf_addons.accesos.contratistas_sync import SyncError

    caseta.guardadas["con1"] = {"llave": llave_publica(SUYA), "leida": AHORA - 25 * HORA}
    caseta.sync_llamar.side_effect = SyncError("no dejó entrar", status=401)
    motivos(caseta, generado(0))
    caseta.__dict__["_qr_pedidos"]["con1"]["hilo"].join(5)
    assert "No se pudo comprobar" in motivos(caseta, generado(0))[0]


@pytest.mark.unit
@pytest.mark.target("llave_publica")
def test_sin_apikey_no_se_firma():
    """Con una llave conocida cualquiera podría generar QR."""
    from lkf_addons.accesos.contratistas_qr import llave_publica

    with pytest.raises(ValueError):
        llave_publica("")


@pytest.mark.unit
@pytest.mark.target("_qr_pedir_llave")
def test_si_la_otra_cuenta_se_cuelga_la_caseta_no_espera(caseta, mocker):
    """Una llamada puede tardar minutos y Sanic corta a los 60 s. No se vuelve
    a llamar por cada lectura, y la llave se guarda cuando por fin llega."""
    import threading

    contesta = threading.Event()
    buena = caseta.sync_llamar.return_value
    caseta.sync_llamar.side_effect = lambda *a: contesta.wait(5) and buena
    mocker.patch("lkf_addons.accesos.contratistas_qr.ESPERA_LLAVE", 0.05)
    for _ in range(2):
        assert "No se pudo comprobar" in motivos(caseta, generado(0))[0]
    assert caseta.sync_llamar.call_count == 1
    contesta.set()
    caseta.__dict__["_qr_pedidos"]["con1"]["hilo"].join(5)
    assert motivos(caseta, generado(0)) == []


@pytest.mark.unit
@pytest.mark.target("_qr_conexion_de")
def test_la_llave_que_vale_depende_de_quien_es_el_empleado(accesos_no_api, mocker):
    """Del contratista conectado, la suya; sin relación o empleado propio, la de esta cuenta."""
    acc = accesos_no_api
    duena = {"answers": {acc.ctr_f["empleados"]["empresa_id"]: "contratista"}}
    mocker.patch.object(acc, "ctr_empresa_propia", return_value={"_id": "yo"})
    empleado = mocker.patch.object(acc, "_acc_empleado", return_value=duena)
    relacion = mocker.patch.object(acc, "_ctr_find", return_value={"_id": "rel"})
    mocker.patch.object(acc, "sync_conexion", side_effect=lambda rel, rol, estados: (rel, rol, estados))
    assert acc._qr_conexion_de(EMP) == ("rel", "Cliente", ("Aceptada", "Suspendida"))
    relacion.return_value = None
    assert acc._qr_conexion_de(EMP) is None
    empleado.return_value = {"answers": {acc.ctr_f["empleados"]["empresa_id"]: "yo"}}
    assert acc._qr_conexion_de(EMP) is None


@pytest.mark.unit
@pytest.mark.target("_qr_firma_valida")
def test_con_la_conexion_suspendida_no_se_llama_a_la_otra_cuenta(caseta):
    """Vale la llave que ya se tenía; la firma de esta cuenta sigue sin valer."""
    from lkf_addons.accesos.contratistas_qr import llave_publica

    estado = caseta.ctr_f["conexiones_entre_cuentas"]["estado"]
    caseta._qr_conexion_de.return_value = {"_id": "con1", "answers": {estado: "suspendida"}}
    caseta.guardadas["con1"] = {"llave": llave_publica(SUYA), "leida": AHORA - 25 * HORA}
    assert motivos(caseta, generado(0)) == []
    assert "no es válido" in motivos(caseta, generado(0, llave=MIA))[0]
    caseta.sync_llamar.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("_qr_firma_valida")
def test_el_cliente_no_firma_por_un_contratista_conectado(caseta):
    """Solo la cuenta del contratista genera el QR de su gente."""
    assert "no es válido" in motivos(caseta, generado(0, llave=MIA))[0]


@pytest.mark.unit
@pytest.mark.target("_qr_motivo_rechazo")
def test_entra_con_un_qr_generado_en_la_cuenta_del_cliente(caseta):
    """Un contratista sin cuenta propia trabaja dentro de la del cliente."""
    caseta._qr_conexion_de.return_value = None
    assert motivos(caseta, generado(0, llave=MIA)) == []


@pytest.mark.unit
@pytest.mark.target("buscar_qr_caseta")
def test_con_la_vigencia_apagada_todo_sigue_igual(caseta):
    """El default: sirve el QR fijo impreso y uno viejo."""
    caseta.get_vigencia_qr.return_value = {"horas": None}
    assert motivos(caseta, f"EMP:{EMP}") == motivos(caseta, generado(900)) == []


@pytest.mark.unit
@pytest.mark.target("buscar_qr_caseta")
def test_para_salir_no_importa_que_haya_vencido(caseta):
    """Quien entró ayer tiene que poder salir hoy."""
    caseta.get_list_last_user_move.return_value = [{"status_visita": "entrada"}]
    ev = caseta.buscar_qr_caseta(generado(30))
    assert ev["tipo_movimiento"] == "Salida" and ev["permitido"]


@pytest.mark.unit
@pytest.mark.target("acceso_empleado")
def test_la_entrada_tampoco_se_registra_con_un_qr_vencido(caseta, mocker):
    """Ni con la autorización del guardia: la pantalla no es la única guarda."""
    mocker.patch.object(caseta, "LKFException", side_effect=lambda e: (_ for _ in ()).throw(Exception(e["msg"])))
    guardar = mocker.patch.object(caseta, "_do_access")
    for extra in ({}, {"autorizar": True, "motivo_autorizacion": "lo conozco"}):
        with pytest.raises(Exception, match="ya venció"):
            caseta.acceso_empleado(generado(25), "Planta", "Caseta", **extra)
    guardar.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("set_vigencia_qr")
def test_la_vigencia_se_guarda_en_la_empresa_propia(accesos_no_api, mocker):
    """De 1 a 720 horas; vacío la apaga sin tocar lo demás."""
    acc = accesos_no_api
    acc.EMPRESAS_FORM = 1
    campo = acc.ctr_f["empresas"]["qr_vigencia_horas"]
    propia = {"_id": "e1", "answers": {"otro": 1, campo: 8}}
    mocker.patch.object(acc, "ctr_empresa_propia", return_value=propia)
    activa = mocker.patch.object(acc, "ctr_empresa_activa_id", return_value="e1")
    mocker.patch.object(acc, "LKFException", side_effect=lambda e: (_ for _ in ()).throw(Exception(e["msg"])))
    patch = mocker.patch.object(acc, "_ctr_patch")
    acc.CONEXIONES_FORM = 2
    mocker.patch.object(acc, "_ctr_find", return_value=[{"_id": "con1"}, {"_id": "con2"}])
    llave = mocker.patch.object(acc, "_qr_pedir_llave")
    assert acc.get_vigencia_qr() == {"horas": 8}
    acc.set_vigencia_qr("24")
    assert patch.call_args.args[2] == {"otro": 1, campo: 24}
    # Las llaves se piden al prenderla: si no, falla el primer QR que lea la caseta.
    assert [c.args[0]["_id"] for c in llave.call_args_list] == ["con1", "con2"]
    llave.reset_mock()
    acc.set_vigencia_qr("")
    llave.assert_not_called()
    assert patch.call_args.args[2] == {"otro": 1}
    patch.reset_mock()
    for malo in (0, 721, "ocho"):
        with pytest.raises(Exception):
            acc.set_vigencia_qr(malo)
    activa.return_value = "contratista-invitado"
    with pytest.raises(Exception, match="Solo la empresa"):
        acc.set_vigencia_qr(24)
    patch.assert_not_called()
