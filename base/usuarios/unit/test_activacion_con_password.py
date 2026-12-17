# coding: utf-8

"""
Alta de un usuario con contraseña capturada (Excel o modal): el workflow
"Activacion con contrasena capturada" llama a activate_with_password, que pasa
el registro de Usuarios de "creado" a "activado". El usuario nace inactivo en
LinkaForm, así que antes de cambiar el estatus hay que activarlo
(activate_user), igual que cuando el usuario fija su contraseña con la liga.
Ticket 2612-1875: el registro quedaba "activado" y el usuario, "Activo: No".
"""

import pytest

from ..data.usuarios_data import (
    USUARIO_NUEVO,
    USUARIOS_FORM,
    REGISTRO_USUARIO,
    USER_ID_LKF,
    EDITADO_OK,
    ESTATUS_CREADO,
    ESTATUS_ACTIVADO,
)

pytestmark = pytest.mark.back("sanic")


def registro_con_password(admin, mocker):
    """Registro de Usuarios en "creado" sin liga ni token (alta con contraseña
    capturada); regresa sus respuestas y los mocks de LinkaForm y del guardado."""
    f = admin.user_fields
    answers = {
        f["status"]: ESTATUS_CREADO,
        f["user_id"]: USER_ID_LKF,
        f["username"]: USUARIO_NUEVO["username"],
    }
    mocker.patch.object(type(admin), "usuarios_form", new_callable=mocker.PropertyMock, return_value=USUARIOS_FORM)
    cr = mocker.MagicMock()
    cr.find_one.return_value = {"_id": REGISTRO_USUARIO, "form_id": USUARIOS_FORM, "answers": dict(answers)}
    mocker.patch.object(admin, "cr", cr, create=True)
    return answers, {
        "activar": mocker.patch.object(admin.lkf_api, "activate_user"),
        "consultar": mocker.patch.object(admin.lkf_api, "get_user_by_id"),
        "registro": mocker.patch.object(admin.lkf_api, "patch_multi_record", return_value=dict(EDITADO_OK)),
    }


@pytest.mark.unit
@pytest.mark.bug(1875)
@pytest.mark.target("activate_with_password", "_activate_lkf_user")
def test_alta_con_password_activa_al_usuario_en_linkaform_antes_de_marcarlo_activado(usuarios_admin, mocker):
    """
    Con el registro en "creado" sin liga, activate_with_password debe activar
    al usuario en LinkaForm por su username y solo después guardar el estatus
    "activado" en el registro.
    """
    admin = usuarios_admin
    f = admin.user_fields
    answers, mocks = registro_con_password(admin, mocker)
    orden = mocker.MagicMock()
    orden.attach_mock(mocks["activar"], "activar")
    orden.attach_mock(mocks["registro"], "registro")
    mocks["activar"].return_value = {"status_code": 202}

    res = admin.activate_with_password(record_id=REGISTRO_USUARIO, answers=answers)

    assert res == {"status": ESTATUS_ACTIVADO}
    mocks["activar"].assert_called_once()
    assert mocks["activar"].call_args.args[0] == USUARIO_NUEVO["username"]
    assert mocks["registro"].call_args.kwargs["answers"] == {f["status"]: ESTATUS_ACTIVADO}
    llamadas = [c[0] for c in orden.mock_calls]
    assert llamadas.index("activar") < llamadas.index("registro"), \
        f"Se marcó 'activado' antes de activar al usuario: {llamadas}"


@pytest.mark.unit
@pytest.mark.bug(1875)
@pytest.mark.target("activate_with_password", "_activate_lkf_user")
def test_si_linkaform_no_activa_al_usuario_el_registro_sigue_en_creado(usuarios_admin, mocker):
    """
    activate_user responde 400 cuando el usuario ya estaba activo, pero
    también cuando la activación falla: se confirma con is_active. Si sigue
    inactivo, activate_with_password debe dar error sin marcar "activado", para
    que no corra la fase 2 y se pueda reintentar.
    """
    admin = usuarios_admin
    answers, mocks = registro_con_password(admin, mocker)
    mocks["activar"].return_value = {"status_code": 400, "json": {"error": "no se pudo activar"}}
    mocks["consultar"].return_value = {"id": USER_ID_LKF, "is_active": False}

    with pytest.raises(Exception, match="no se pudo activar"):
        admin.activate_with_password(record_id=REGISTRO_USUARIO, answers=answers)

    mocks["consultar"].assert_called_once()
    mocks["registro"].assert_not_called()


@pytest.mark.unit
@pytest.mark.bug(1875)
@pytest.mark.target("activate_with_password", "_activate_lkf_user")
def test_si_el_usuario_ya_estaba_activo_el_registro_pasa_a_activado(usuarios_admin, mocker):
    """
    En un reintento el usuario ya está activo y activate_user responde 400:
    confirmado con is_active, activate_with_password debe seguir y marcar el
    registro "activado" sin error.
    """
    admin = usuarios_admin
    f = admin.user_fields
    answers, mocks = registro_con_password(admin, mocker)
    mocks["activar"].return_value = {"status_code": 400, "json": {"error": "ya activo"}}
    mocks["consultar"].return_value = {"id": USER_ID_LKF, "username": USUARIO_NUEVO["username"], "is_active": True}

    res = admin.activate_with_password(record_id=REGISTRO_USUARIO, answers=answers)

    assert res == {"status": ESTATUS_ACTIVADO}
    mocks["consultar"].assert_called_once()
    assert mocks["registro"].call_args.kwargs["answers"] == {f["status"]: ESTATUS_ACTIVADO}


@pytest.mark.unit
@pytest.mark.bug(1875)
@pytest.mark.target("activate_with_password", "_activate_lkf_user")
def test_el_usuario_que_se_activa_sale_del_registro_guardado_no_del_payload(usuarios_admin, mocker):
    """
    La ruta /base/activate_with_password recibe answers del cliente: el
    username y el Id de Usuario que se activan deben salir del registro
    guardado, para que no sirva para activar a otro usuario.
    """
    admin = usuarios_admin
    f = admin.user_fields
    answers, mocks = registro_con_password(admin, mocker)
    mocks["activar"].return_value = {"status_code": 202}
    payload = dict(answers)
    payload[f["username"]] = "otro.usuario"
    payload[f["user_id"]] = USER_ID_LKF + 1

    admin.activate_with_password(record_id=REGISTRO_USUARIO, answers=payload)

    assert mocks["activar"].call_args.args[0] == USUARIO_NUEVO["username"]
