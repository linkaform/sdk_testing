# coding: utf-8

"""Contratistas: invitaciones por correo (R-02). Back: contratistas_invitaciones.py
y contratistas_conexiones.py. Se invita a alguien que todavía no es empresa de la
cuenta; la empresa y la relación nacen al aceptar. Se corren a mano (no están en
test_unit_cases.py) y no mandan correos.
"""

import json

import pytest

from ..data.contratistas_data import CLIENTE, CONTRATISTA
from .test_unit_cases import hoy_fijo, mensaje

pytestmark = pytest.mark.back("sanic")

CONEXIONES, EMPRESAS, RELACIONES = 9101, 9102, 9103
ORIGEN = "https://sp.clave10.com"
INVITADO = {"razon_social": "Montajes del Bajío", "email": "Contacto@Montajes.mx ", "telefono": "81 1234 5678",
            "mensaje": "Hola <b>equipo</b>"}
SOLICITUD = {"razon_social": "Montajes del Bajío", "rfc": "MBA010203AB1", "contacto": "Ana Pérez",
             "email": "ana@montajes.mx", "telefono": "8112345678"}


def opt(valor):
    from lkf_addons.accesos.contratistas_contratos import opt as _opt
    return _opt(valor)


@pytest.fixture
def cuenta(accesos_no_api, mocker):
    """Una cuenta en memoria: `acc.bd[forma][id]` son sus registros y `acc.correos` lo enviado."""
    acc = accesos_no_api
    hoy_fijo(acc, mocker)
    fe = acc.ctr_f["empresas"]
    acc.bd = {CONEXIONES: {}, RELACIONES: {}, EMPRESAS: {
        CLIENTE: {fe["razon_social"]: "Mi Empresa", fe["rfc"]: "MEM010203AB1", fe["es_propia"]: opt("Sí")}}}
    acc.correos = []
    for nombre, form in (("CONEXIONES_FORM", CONEXIONES), ("EMPRESAS_FORM", EMPRESAS), ("RELACIONES_FORM", RELACIONES)):
        mocker.patch.object(acc, nombre, form, create=True)

    def coincide(a, match):
        def uno(k, v):
            if k == "$or":
                return any(coincide(a, m) for m in v)
            valor = a.get(k.replace("answers.", ""))
            if isinstance(v, dict):
                return (valor in v["$in"]) if "$in" in v else valor != v["$ne"]
            return valor == v
        return all(uno(k, v) for k, v in match.items())

    def buscar(form, match=None, one=False, **_k):
        filas = [{"_id": i, "answers": a} for i, a in acc.bd[form].items() if coincide(a, match or {})]
        return (filas[0] if filas else None) if one else filas

    def leer(form, i):
        return {"_id": i, "answers": dict(acc.bd[form][i])} if i in acc.bd[form] else None

    remoto = mocker.Mock()
    remoto.upsert.side_effect = remoto.reemplazar.side_effect = lambda form, i, a, *_: acc.bd[form].__setitem__(i, dict(a))
    mocker.patch.object(acc, "_ctr_find", side_effect=buscar)
    mocker.patch.object(acc, "_ctr_get", side_effect=leer)
    mocker.patch.object(acc, "cr", mocker.Mock(find_one=mocker.Mock(return_value=None)))
    mocker.patch.object(acc, "sync_yo_remoto", return_value=remoto)
    mocker.patch.object(acc, "sync_mi_cuenta", return_value="126")
    mocker.patch.object(acc, "ctr_empresa_activa_id", return_value=CLIENTE)
    mocker.patch.object(acc, "_rel_reqs_empresa", return_value={})
    mocker.patch.object(acc, "_ntf_enviar_correo", side_effect=lambda dest, titulo, msj: acc.correos.append((dest["email"], msj)))
    return acc


def invitar(acc, direccion="contratistas"):
    r = acc.invitar_empresa(direccion, INVITADO, ORIGEN)
    return r["conexion"]["id"], r["token"]


def estado(acc, conexion_id):
    return acc.bd[CONEXIONES][conexion_id][acc.ctr_f["conexiones_entre_cuentas"]["estado"]]


def falla(dice, funcion, *args):
    """`dice`: palabras del aviso, para que otro error no cuente como la regla."""
    with pytest.raises(Exception) as exc:  # LKFException, armada por la instancia
        funcion(*args)
    assert dice in mensaje(exc)


@pytest.mark.unit
@pytest.mark.target("invitar_empresa")
def test_invitar_manda_la_liga_y_no_crea_empresa_ni_relacion(cuenta):
    """La empresa y la relación nacen al aceptar: invitar no ensucia la lista."""
    conexion_id, token = invitar(cuenta)

    (correo, texto), = cuenta.correos
    assert correo == "contacto@montajes.mx"
    assert f"{ORIGEN}/auth/invitacion?c=126&x={conexion_id}#t={token}" in texto
    assert "<b>" not in texto, "El mensaje del usuario entra al correo con etiquetas"
    assert list(cuenta.bd[EMPRESAS]) == [CLIENTE] and not cuenta.bd[RELACIONES]
    assert token not in json.dumps(cuenta.bd[CONEXIONES]), "El token se guarda en claro"


@pytest.mark.unit
@pytest.mark.target("invitar_empresa")
def test_la_liga_solo_apunta_a_clave10(cuenta):
    """Con otro origen, el correo de Clave 10 llevaría a un sitio ajeno con el token."""
    r = cuenta.invitar_empresa("contratistas", INVITADO, "https://clave10.com.malo.mx")

    assert r["correo_enviado"] is False and cuenta.correos == []


@pytest.mark.unit
@pytest.mark.target("invitar_empresa")
def test_no_se_invita_dos_veces_el_mismo_correo(cuenta):
    invitar(cuenta)
    falla("invitación pendiente", cuenta.invitar_empresa, "contratistas", INVITADO, ORIGEN)
    assert len(cuenta.bd[CONEXIONES]) == 1


@pytest.mark.unit
@pytest.mark.target("reenviar_invitacion")
def test_reenviar_anula_la_liga_anterior(cuenta):
    conexion_id, viejo = invitar(cuenta)

    nuevo = cuenta.reenviar_invitacion(conexion_id, ORIGEN)["token"]

    falla("no es válida", cuenta.ver_invitacion, conexion_id, viejo)
    assert cuenta.ver_invitacion(conexion_id, nuevo)["contratista"] == "Montajes del Bajío"
    assert len(cuenta.correos) == 2


@pytest.mark.unit
@pytest.mark.target("cancelar_invitacion")
def test_una_invitacion_cancelada_ya_no_abre_ni_sale_en_la_lista(cuenta):
    conexion_id, token = invitar(cuenta)

    cuenta.cancelar_invitacion(conexion_id)

    falla("no es válida", cuenta.ver_invitacion, conexion_id, token)
    assert cuenta.list_invitaciones("contratistas") == []


@pytest.mark.unit
@pytest.mark.target("_cnx_invitacion")
def test_una_invitacion_vencida_no_abre(cuenta):
    conexion_id, token = invitar(cuenta)
    cuenta.bd[CONEXIONES][conexion_id][cuenta.ctr_f["conexiones_entre_cuentas"]["token_vence"]] = "2026-01-01 00:00:00"

    falla("venció", cuenta.ver_invitacion, conexion_id, token)
    assert cuenta.list_invitaciones("contratistas")[0]["vencida"] is True


@pytest.mark.unit
@pytest.mark.target("solicitar_cuenta")
def test_sin_cuenta_queda_en_solicitud_pendiente_y_la_misma_liga_sigue_sirviendo(cuenta):
    """Soporte crea la cuenta después: la liga del correo tiene que conectar."""
    conexion_id, token = invitar(cuenta)

    cuenta.solicitar_cuenta(conexion_id, token, SOLICITUD)

    assert estado(cuenta, conexion_id) == opt("Solicitud pendiente")
    assert cuenta.ver_invitacion(conexion_id, token)["solicitud"] is True
    assert cuenta.list_invitaciones("contratistas")[0]["solicitud"]["rfc"] == SOLICITUD["rfc"]


@pytest.mark.unit
@pytest.mark.target("solicitar_cuenta")
def test_la_solicitud_pide_token_y_rfc_validos(cuenta):
    conexion_id, token = invitar(cuenta)
    falla("no es válida", cuenta.solicitar_cuenta, conexion_id, "otro-token", SOLICITUD)
    falla("RFC", cuenta.solicitar_cuenta, conexion_id, token, {**SOLICITUD, "rfc": "123"})
    assert estado(cuenta, conexion_id) == opt("Invitada")


EMPRESA_REMOTA = {"id": CONTRATISTA, "razon_social": "Montajes del Bajío", "rfc": "MBA010203AB1"}
RESERVADO = "6900000000000000000000e7"


@pytest.mark.unit
@pytest.mark.target("cnx_relacion_con_contratista")
def test_al_aceptar_nacen_la_empresa_y_la_relacion_con_los_ids_de_la_invitacion(cuenta):
    """Los mismos ids en las dos cuentas: si cambian, la sync no liga los contratos."""
    fe, fr = cuenta.ctr_f["empresas"], cuenta.ctr_f["relaciones_entre_empresas"]

    assert cuenta.cnx_relacion_con_contratista(RESERVADO, EMPRESA_REMOTA, "10") == RESERVADO

    assert cuenta.bd[EMPRESAS][CONTRATISTA][fe["cuenta_id"]] == "10"
    rel = cuenta.bd[RELACIONES][RESERVADO]
    assert (rel[fr["cliente_id"]], rel[fr["contratista_id"]]) == (CLIENTE, CONTRATISTA)


@pytest.mark.unit
@pytest.mark.target("cnx_relacion_con_contratista")
def test_si_la_cuenta_ya_era_contratista_se_reusa_su_empresa_y_su_relacion(cuenta):
    fe, fr = cuenta.ctr_f["empresas"], cuenta.ctr_f["relaciones_entre_empresas"]
    cuenta.bd[EMPRESAS]["ya"] = {fe["rfc"]: "MBA010203AB1", fe["razon_social"]: "Montajes", fe["cuenta_id"]: "10"}
    cuenta.bd[RELACIONES]["rel"] = {fr["cliente_id"]: CLIENTE, fr["contratista_id"]: "ya", fr["estatus"]: opt("Activo")}

    assert cuenta.cnx_relacion_con_contratista(RESERVADO, EMPRESA_REMOTA, "10") == "rel"
    assert len(cuenta.bd[EMPRESAS]) == 2 and len(cuenta.bd[RELACIONES]) == 1


@pytest.mark.unit
@pytest.mark.target("cnx_relacion_con_contratista")
def test_decir_el_rfc_de_otro_contratista_no_da_su_empresa(cuenta):
    """El RFC lo dice la otra cuenta: con él se quedaría con los contratos y documentos
    de un contratista que todavía no se conecta."""
    fe = cuenta.ctr_f["empresas"]
    cuenta.bd[EMPRESAS]["ajena"] = {fe["rfc"]: "MBA010203AB1", fe["razon_social"]: "Montajes"}

    falla("Ya hay un contratista", cuenta.cnx_relacion_con_contratista, RESERVADO, EMPRESA_REMOTA, "10")

    assert set(cuenta.bd[EMPRESAS]) == {CLIENTE, "ajena"} and not cuenta.bd[RELACIONES]


@pytest.fixture
def canjear(cuenta, mocker):
    """canjear(conexion_id, token, cuenta_remota): lo que manda la cuenta del contratista."""
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
    from lkf_addons.accesos import contratistas_conexiones as mod

    mocker.patch.object(cuenta, "cnx_alta_usuario", return_value=(77, "llave-nueva"))
    mocker.patch.object(cuenta, "sync_guardar_api_key", side_effect=lambda k: f"cifrada-{k}")
    mocker.patch.object(cuenta, "_cnx_otra_relacion_conectada", return_value=None)

    def hacer(conexion_id, token, remota="10"):
        login = mocker.Mock(status_code=200, content=b"x")
        login.json.return_value = {"user": {"parent_info": {"id": int(remota)}}}
        mocker.patch.object(mod.requests, "post", return_value=login)
        mia = X25519PrivateKey.generate()
        secreto = mod._x25519_secreto(mia, cuenta.ver_invitacion(conexion_id, token)["llave"])
        cred = {"username": "u", "api_key": "k", "empresa_id": CONTRATISTA, "empresa": EMPRESA_REMOTA}
        return cuenta.canjear_invitacion(conexion_id, token, mod.sync_cifrar(json.dumps(cred), secreto, "canje"),
                                         mod._x25519_publica(mia))
    return hacer


@pytest.mark.unit
@pytest.mark.target("canjear_invitacion")
def test_el_canje_de_una_invitacion_por_correo_crea_la_relacion_y_conecta(cuenta, canjear):
    conexion_id, token = invitar(cuenta)
    reservado = cuenta.bd[CONEXIONES][conexion_id][cuenta.ctr_f["conexiones_entre_cuentas"]["relacion_id"]]

    r = canjear(conexion_id, token)

    assert r["relacion_id"] == reservado and reservado in cuenta.bd[RELACIONES]
    assert estado(cuenta, conexion_id) == opt("Aceptada")


@pytest.mark.unit
@pytest.mark.target("canjear_invitacion")
def test_el_canje_se_repite_solo_desde_la_misma_cuenta(cuenta, canjear):
    """Si la respuesta se pierde, aquí queda Aceptada y allá no: tiene que poder repetir.
    Otra cuenta con la misma liga no."""
    conexion_id, token = invitar(cuenta)
    primera = canjear(conexion_id, token)

    assert canjear(conexion_id, token)["relacion_id"] == primera["relacion_id"]
    falla("no es válida", canjear, conexion_id, token, "999")
    falla("no es válida", cuenta.solicitar_cuenta, conexion_id, token, SOLICITUD)
    assert len(cuenta.bd[RELACIONES]) == 1 and estado(cuenta, conexion_id) == opt("Aceptada")


@pytest.mark.unit
@pytest.mark.target("list_conexiones")
def test_una_conexion_cancelada_no_tapa_la_vigente(cuenta, mocker):
    """El detalle de la relación usa la primera conexión que regresa la lista."""
    fx = cuenta.ctr_f["conexiones_entre_cuentas"]
    mocker.patch.object(cuenta, "_rel_visible", return_value={})
    for i, e in (("vieja", "Cancelada"), ("nueva", "Aceptada")):
        cuenta.bd[CONEXIONES][i] = {fx["relacion_id"]: RESERVADO, fx["estado"]: opt(e), fx["rol_local"]: opt("Cliente")}

    assert [c["id"] for c in cuenta.list_conexiones(RESERVADO)] == ["nueva"]


@pytest.mark.unit
@pytest.mark.target("cnx_aceptar_como_cliente")
def test_invitar_cliente_la_relacion_nace_en_la_cuenta_del_cliente(cuenta, mocker):
    """Espejo: me invitó un contratista. Creo la relación y le regreso una invitación
    mía, que es la que su cuenta acepta."""
    llamar = mocker.patch.object(cuenta, "_cnx_llamar_publico", return_value={"en_proceso": True})
    inv = {"relacion_id": RESERVADO, "empresa": EMPRESA_REMOTA, "cliente": "Mi Empresa", "contratista": "Montajes"}

    r = cuenta.cnx_aceptar_como_cliente(inv, "10", "cnx-remota", "token-remoto")

    cuenta_destino, op, datos = llamar.call_args.args
    assert (cuenta_destino, op, r["en_proceso"]) == ("10", "completar_invitacion", True)
    assert datos["token"] == "token-remoto" and RESERVADO in cuenta.bd[RELACIONES]
    assert cuenta.ver_invitacion(datos["conexion_cliente"], datos["token_cliente"])["relacion_id"] == RESERVADO


@pytest.mark.unit
@pytest.mark.target("cnx_aceptar_como_cliente")
def test_invitar_cliente_se_puede_volver_a_aceptar_si_la_otra_cuenta_no_termino(cuenta, mocker):
    """El cliente ya quedó Aceptada y el contratista sigue pendiente: aceptar otra vez
    manda otro token y no regresa la conexión a Invitada."""
    fx = cuenta.ctr_f["conexiones_entre_cuentas"]
    llamar = mocker.patch.object(cuenta, "_cnx_llamar_publico", return_value={"en_proceso": True})
    inv = {"relacion_id": RESERVADO, "empresa": EMPRESA_REMOTA, "cliente": "Mi Empresa", "contratista": "Montajes"}
    mia = cuenta.cnx_aceptar_como_cliente(inv, "10", "cnx-remota", "t")["conexion"]["id"]
    cuenta.bd[CONEXIONES][mia].update({fx["estado"]: opt("Aceptada"), fx["cuenta_remota"]: "10"})

    cuenta.cnx_aceptar_como_cliente(inv, "10", "cnx-remota", "t")

    assert list(cuenta.bd[CONEXIONES]) == [mia] and estado(cuenta, mia) == opt("Aceptada")
    assert cuenta.ver_invitacion(mia, llamar.call_args.args[2]["token_cliente"])["relacion_id"] == RESERVADO


@pytest.mark.unit
@pytest.mark.target("completar_invitacion")
def test_una_invitacion_a_contratista_no_se_completa_como_cliente(cuenta, mocker):
    """completar_invitacion es pública: solo sirve para la invitación que mandó esta
    cuenta como contratista."""
    aceptar = mocker.patch.object(cuenta, "_cnx_aceptar")
    conexion_id, token = invitar(cuenta)
    falla("no es para un cliente", cuenta.completar_invitacion, conexion_id, token, "10", "x", "t")
    aceptar.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("invitar_empresa")
def test_una_empresa_registrada_en_la_cuenta_no_invita(cuenta, mocker):
    mocker.patch.object(cuenta, "ctr_empresa_activa_id", return_value=CONTRATISTA)
    falla("Solo un usuario", cuenta.invitar_empresa, "contratistas", INVITADO, ORIGEN)
    assert cuenta.correos == [] and not cuenta.bd[CONEXIONES]


@pytest.mark.unit
@pytest.mark.target("_cnx_aceptar")
def test_reintentar_la_aceptacion_no_da_de_alta_otro_usuario(cuenta, mocker):
    """El primer canje creó la relación y falló: en el reintento la invitación ya trae
    folio. Con otro usuario se gasta otra licencia y las credenciales no coinciden."""
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
    from lkf_addons.accesos import contratistas_conexiones as mod

    alta = mocker.patch.object(cuenta, "cnx_alta_usuario", return_value=(77, "llave"))
    llave = mod._x25519_publica(X25519PrivateKey.generate())
    folios = iter(["", "R-0001"])

    def cliente(_cuenta, op, _datos):
        if op == "canjear_invitacion":
            raise RuntimeError("se cortó")
        return {"relacion_id": RESERVADO, "relacion_folio": next(folios), "cliente": "C", "llave": llave}
    mocker.patch.object(cuenta, "_cnx_llamar_publico", side_effect=cliente)

    for _ in range(2):
        falla("se cortó", cuenta._cnx_aceptar, "10", "6900000000000000000000c1", "t")

    primero, segundo = (c.args[0] for c in alta.call_args_list)
    assert primero == segundo


@pytest.mark.unit
@pytest.mark.target("completar_invitacion")
def test_completar_acepta_una_sola_vez_a_la_vez(cuenta, mocker):
    """Dos llamadas juntas darían de alta dos usuarios: la segunda espera su turno."""
    import threading
    empezo, seguir = threading.Event(), threading.Event()

    def aceptar(*_a):
        empezo.set()
        seguir.wait(5)
    llamada = mocker.patch.object(cuenta, "_cnx_aceptar", side_effect=aceptar)
    conexion_id, token = invitar(cuenta, "clientes")
    datos = (conexion_id, token, "10", "6900000000000000000000c1", "token-cliente")

    try:
        assert cuenta.completar_invitacion(*datos) == {"en_proceso": True}
        assert empezo.wait(5)
        falla("en proceso", cuenta.completar_invitacion, *datos)
    finally:
        seguir.set()

    assert llamada.call_count == 1


@pytest.mark.unit
@pytest.mark.target("solicitar_cuenta")
def test_la_solicitud_avisa_a_soporte_aunque_la_cuenta_no_tenga_correo_propio(cuenta):
    """Sin aviso nadie crea la cuenta y el invitado se queda esperando."""
    conexion_id, token = invitar(cuenta)

    cuenta.solicitar_cuenta(conexion_id, token, SOLICITUD)
    cuenta.solicitar_cuenta(conexion_id, token, SOLICITUD)

    assert len(cuenta.correos) == 2, "Uno de la invitación y uno solo a soporte"


@pytest.mark.unit
@pytest.mark.target("solicitar_cuenta")
def test_una_cuenta_puede_tener_su_propio_correo_de_soporte(cuenta, mocker):
    mocker.patch.dict(cuenta.settings.config, {"CONTRATISTAS_CORREO_SOPORTE": "soporte@ejemplo.mx"})
    conexion_id, token = invitar(cuenta)

    cuenta.solicitar_cuenta(conexion_id, token, SOLICITUD)

    assert [c for c, _ in cuenta.correos] == ["contacto@montajes.mx", "soporte@ejemplo.mx"]
