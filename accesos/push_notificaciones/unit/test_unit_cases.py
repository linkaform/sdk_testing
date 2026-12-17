# coding: utf-8
"""Push notifications (Expo) de la app de Clave10.

Unitarios principales de la sección (máximo 10) y sus C10_TRIGGERS:
./lkf test corre este archivo cuando cambia alguna función de C10_TRIGGERS.
Solo existe en addons (lkf_addons/addons/accesos/push_notificaciones.py): los
tests llevan back("addons") y en Sanic salen SKIPPED. Sin red ni Couch: Expo
y CouchDB van mockeados.
"""

import sys
from unittest.mock import MagicMock

import pytest

from ..data.push_data import (
    TOKEN_A,
    TOKEN_B,
    TOKEN_INVALIDO,
    PASE_ID,
    FOLIO,
    USER_VISITADO,
    USER_OTRO_VISITADO,
    FakeCouch,
    FakeCouchServer,
)

pytestmark = pytest.mark.back("addons")

C10_TRIGGERS = [
    "guardar_push_token",
    "borrar_push_token",
    "enviar_push",
    "_notificar_autorizacion_auto_registro",
    "_push_autorizacion_auto_registro",
    "enviar_autorizacion_inbox",
]


def _couch(mocker, acc, dbs=None):
    server = FakeCouchServer(dbs)
    mocker.patch.object(acc, "get_couch_user_db", side_effect=server)
    return server


def _requests(mocker, acc):
    """El `requests` del módulo push_notificaciones, mockeado."""
    mod = sys.modules[acc.enviar_push.__func__.__module__]
    fake = MagicMock()
    mocker.patch.object(mod, "requests", fake)
    return fake


def _tickets(*estados):
    resp = MagicMock(status_code=200)
    resp.json.return_value = {"data": [
        {"status": "ok", "id": "x"} if e == "ok"
        else {"status": "error", "message": e, "details": {"error": e}}
        for e in estados
    ]}
    return resp


def _pase_auto_registro(acc, *visitados):
    """answers de un pase de auto registro por autorizar, con sus visitados."""
    cat = acc.CONF_AREA_EMPLEADOS_CAT_OBJ_ID
    return {
        acc.pase_entrada_fields["status_pase"]: "por_autorizar",
        acc.pase_entrada_fields["walkin_nombre"]: "Juan Pérez López",
        acc.pase_entrada_fields["tema_cita"]: "Entrega de material",
        acc.mf["grupo_visitados"]: [{cat: {
            acc.mf["nombre_empleado"]: nombre,
            acc.mf["id_usuario"]: [int(user_id)] if user_id else [""],
        }} for nombre, user_id in visitados],
    }


# --- tokens ---
@pytest.mark.unit
@pytest.mark.target("guardar_push_token", "borrar_push_token")
def test_token_se_guarda_sin_duplicar_y_se_borra(accesos_no_api, mocker):
    """
    El token de Expo vive en clave_{user_id}/push_tokens. Guardarlo dos
    veces no lo duplica (la app lo manda en cada login) y en el logout se
    borra solo ese token.
    """
    server = _couch(mocker, accesos_no_api)

    accesos_no_api.guardar_push_token(USER_VISITADO, TOKEN_A, "ios")
    accesos_no_api.guardar_push_token(USER_VISITADO, TOKEN_A, "ios")
    accesos_no_api.guardar_push_token(USER_VISITADO, TOKEN_B, "android")
    tokens = server.dbs[f"clave_{USER_VISITADO}"].get("push_tokens")["tokens"]
    assert [t["token"] for t in tokens] == [TOKEN_A, TOKEN_B]

    accesos_no_api.borrar_push_token(USER_VISITADO, TOKEN_A)
    tokens = server.dbs[f"clave_{USER_VISITADO}"].get("push_tokens")["tokens"]
    assert [t["token"] for t in tokens] == [TOKEN_B]


@pytest.mark.unit
@pytest.mark.target("guardar_push_token")
def test_token_invalido_o_sin_usuario_no_se_guarda(accesos_no_api, mocker):
    """
    Un token que no es de Expo se rechaza, y sin usuario de sesión no se
    guarda nada: el script no toma el user_id del payload, para que nadie
    registre su token en la bandeja de otro.
    """
    server = _couch(mocker, accesos_no_api)

    with pytest.raises(Exception, match="Token de Expo"):
        accesos_no_api.guardar_push_token(USER_VISITADO, TOKEN_INVALIDO)
    with pytest.raises(Exception, match="Sin usuario"):
        accesos_no_api.guardar_push_token(None, TOKEN_A)
    assert not server.dbs.get(f"clave_{USER_VISITADO}", FakeCouch("x")).get("push_tokens")


# --- envío ---
@pytest.mark.unit
@pytest.mark.target("enviar_push")
def test_push_quita_tokens_device_not_registered(accesos_no_api, mocker):
    """
    Expo responde un ticket por mensaje. El que regresa DeviceNotRegistered
    (app desinstalada) se quita del doc para no volver a mandarle; los que
    no tienen token se reportan sin error.
    """
    _couch(mocker, accesos_no_api, {
        f"clave_{USER_VISITADO}": FakeCouch(f"clave_{USER_VISITADO}", [
            {"_id": "push_tokens", "tokens": [{"token": TOKEN_A}, {"token": TOKEN_B}]}]),
    })
    req = _requests(mocker, accesos_no_api)
    req.post.return_value = _tickets("ok", "DeviceNotRegistered")

    res = accesos_no_api.enviar_push([USER_VISITADO, USER_OTRO_VISITADO], "Título", "Cuerpo", {"type": "x"})

    assert res["enviados"] == 1
    assert res["sin_token"] == [USER_OTRO_VISITADO]
    mensajes = req.post.call_args.kwargs["json"]
    assert [m["to"] for m in mensajes] == [TOKEN_A, TOKEN_B]
    assert mensajes[0]["data"] == {"type": "x"}
    tokens = accesos_no_api.get_couch_user_db(f"clave_{USER_VISITADO}").get("push_tokens")["tokens"]
    assert [t["token"] for t in tokens] == [TOKEN_A]


@pytest.mark.unit
@pytest.mark.target("enviar_push")
def test_push_no_truena_si_expo_falla(accesos_no_api, mocker):
    """
    Si Expo no responde, enviar_push regresa el error en el resumen y no
    lanza: el push es un aviso, no debe tumbar la creación del pase.
    """
    _couch(mocker, accesos_no_api, {
        f"clave_{USER_VISITADO}": FakeCouch(f"clave_{USER_VISITADO}", [
            {"_id": "push_tokens", "tokens": [{"token": TOKEN_A}]}]),
    })
    req = _requests(mocker, accesos_no_api)
    req.post.side_effect = Exception("timeout")

    res = accesos_no_api.enviar_push([USER_VISITADO], "Título", "Cuerpo")

    assert res["enviados"] == 0
    assert res["errores"]


@pytest.mark.unit
@pytest.mark.target("enviar_push")
def test_error_de_expo_en_toda_la_solicitud_queda_registrado(accesos_no_api, mocker):
    """
    Si Expo rechaza la solicitud completa (401 por EXPO_ACCESS_TOKEN, 400 por
    el payload) responde errors sin data. Ese error debe quedar en el resumen:
    si no, el log dice 0 enviados y 0 errores y parece que no había a quién.
    """
    _couch(mocker, accesos_no_api, {
        f"clave_{USER_VISITADO}": FakeCouch(f"clave_{USER_VISITADO}", [
            {"_id": "push_tokens", "tokens": [{"token": TOKEN_A}]}]),
    })
    req = _requests(mocker, accesos_no_api)
    req.post.return_value = MagicMock(status_code=401)
    req.post.return_value.json.return_value = {"errors": [{"code": "UNAUTHORIZED"}]}

    res = accesos_no_api.enviar_push([USER_VISITADO], "Título", "Cuerpo")

    assert res["enviados"] == 0
    assert "401" in res["errores"][0]["error"]
    assert "UNAUTHORIZED" in res["errores"][0]["error"]


# --- pase de auto registro por autorizar ---
@pytest.mark.unit
@pytest.mark.target("_notificar_autorizacion_auto_registro", "_push_autorizacion_auto_registro", "enviar_autorizacion_inbox")
def test_pendiente_de_autorizacion_llega_con_push_al_visitado(accesos_no_api, mocker):
    """
    Al dejar el pendiente en el inbox de la persona visitada también le llega
    un push, con el data que la app usa para abrir el detalle (type, doc_id,
    folio). Un visitado sin usuario no recibe nada y no rompe nada. El
    created_at del pendiente va en milisegundos, como lo lee la app.
    """
    acc = accesos_no_api
    server = _couch(mocker, acc)
    mocker.patch.object(acc, "get_record_by_id", return_value={"folio": FOLIO})
    push = mocker.patch.object(acc, "enviar_push", return_value={"enviados": 1})
    answers = _pase_auto_registro(acc, ("Maricruz Ramírez", USER_VISITADO), ("Sin Usuario", None))

    res = acc._notificar_autorizacion_auto_registro(PASE_ID, answers, "2026-12-15 13:00:00", "Planta Monterrey")

    assert res == {"notificado": True, "aviso": ""}
    doc = server.dbs[f"clave_{USER_VISITADO}"].get(PASE_ID)
    assert doc["type"] == "autorizacion_acceso"
    # La app lo lee con moment(created_at): en segundos la card sale en 1970
    assert doc["created_at"] > 10**12, f"created_at no está en milisegundos: {doc['created_at']}"
    user_ids, titulo, cuerpo, data = push.call_args.args
    assert user_ids == [USER_VISITADO]
    assert titulo == "Visita por autorizar"
    assert cuerpo == "Juan Pérez López · Entrega de material · Planta Monterrey · 13:00"
    assert data == {"type": "autorizacion_acceso", "doc_id": PASE_ID, "folio": FOLIO}


@pytest.mark.unit
@pytest.mark.target("_notificar_autorizacion_auto_registro")
def test_sin_visitado_con_usuario_no_hay_push(accesos_no_api, mocker):
    """
    Si no se encontró el usuario de la persona visitada, el visitante recibe
    el aviso de siempre y no se intenta ningún push.
    """
    acc = accesos_no_api
    _couch(mocker, acc)
    push = mocker.patch.object(acc, "enviar_push")

    res = acc._notificar_autorizacion_auto_registro(PASE_ID, _pase_auto_registro(acc, ("Sin Usuario", None)))

    assert res["notificado"] is False
    assert res["aviso"]
    push.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("_push_autorizacion_auto_registro")
def test_si_el_push_falla_el_pendiente_queda_igual(accesos_no_api, mocker):
    """
    El push es un aviso extra: si truena, el pendiente ya está en el inbox y
    la respuesta al visitante no cambia.
    """
    acc = accesos_no_api
    server = _couch(mocker, acc)
    mocker.patch.object(acc, "get_record_by_id", return_value={"folio": FOLIO})
    mocker.patch.object(acc, "enviar_push", side_effect=Exception("Couch caído"))

    res = acc._notificar_autorizacion_auto_registro(PASE_ID, _pase_auto_registro(acc, ("Maricruz Ramírez", USER_VISITADO)))

    assert res == {"notificado": True, "aviso": ""}
    assert server.dbs[f"clave_{USER_VISITADO}"].get(PASE_ID)
