"""Unitarios principales de la seccion (maximo 10) y sus C10_TRIGGERS.

./lkf test corre SOLO este archivo cuando cambia alguna funcion de
C10_TRIGGERS. Aqui van los casos principales de cada funcion y las
validaciones mas importantes; los demas unitarios de la seccion viven en
otros archivos de unit/ y se corren a mano.
"""

import pytest
from lkf_back import de
from ..data.turnos_data import (
    PUNTO_ESPERADO,
    GEO_LAT_LONG,
    GEO_LATITUDE_LONGITUDE,
    GEO_LISTA,
    GEO_FALSOS,
    USUARIO_GUARDIA,
    EMPLEADO_GUARDIA,
    LOCATION,
    AREA,
    ROL_GUARDIA,
    ROL_ADMIN,
    CHECKIN_ABIERTO,
    CHECKIN_TIPO_ABIERTA,
    CHECKIN_TIPO_CERRADA,
    GUARDADO_OK,
    GUARDIA_ID,
    ZONA_TURNO,
    ESTATUS_ENTRADA,
    ASISTENCIA_OK,
    ESTATUS_SALIDA,
    FOLIO_TURNO,
    SUPLENTE_NOMBRE,
)

C10_TRIGGERS = [
    "do_checkin",
    "do_checkout",
    "parse_geolocation",
    "require_active_employee",
    "update_delete_suplente",
]


def checkin_simulado(acceso_obj, mocker, caseta_abierta):
    """
    Simula lo que do_checkin consulta antes de guardar: el último turno de la
    caseta, el usuario y su empleado. Regresa los mocks de crear el turno y de
    sumarse al abierto. Se simula el último turno y no is_boot_available,
    porque en addons regresa True con la caseta abierta y en Sanic con la
    caseta libre; así cada back decide con su propia función.
    """
    if caseta_abierta:
        ultimo_turno = {**CHECKIN_ABIERTO, "checkin_type": CHECKIN_TIPO_ABIERTA}
        turno_abierto = dict(CHECKIN_ABIERTO)
    else:
        ultimo_turno = {"checkin_type": CHECKIN_TIPO_CERRADA}
        turno_abierto = {}
    mocker.patch.object(acceso_obj, "get_last_checkin", return_value=ultimo_turno)
    mocker.patch.object(acceso_obj, "get_open_checkin", return_value=turno_abierto)
    mocker.patch.object(acceso_obj.lkf_api, "get_user_by_id", return_value=dict(USUARIO_GUARDIA))
    mocker.patch.object(de(acceso_obj, "get_employee_data"), "get_employee_data", return_value=dict(EMPLEADO_GUARDIA))
    crear = mocker.patch.object(acceso_obj.lkf_api, "post_forms_answers")
    sumar = mocker.patch.object(acceso_obj, "update_guards_checkin")
    return crear, sumar


# --- checkin validaciones ---
@pytest.mark.unit
def test_geolocalizacion_se_normaliza_y_descarta_puntos_falsos(accesos_no_api):
    """
    TB-269: la web y la app mandan la ubicación como {lat, long},
    {latitude, longitude} o [lat, long]; parse_geolocation debe regresar
    siempre [lat, long]. Con 0,0, fuera de rango o texto debe regresar None
    para no guardar un punto falso en el turno.
    """
    acc = accesos_no_api

    for formato in (GEO_LAT_LONG, GEO_LATITUDE_LONGITUDE, GEO_LISTA):
        assert acc.parse_geolocation(formato) == PUNTO_ESPERADO, f"{formato} quedó {acc.parse_geolocation(formato)}"
    for falso in GEO_FALSOS:
        assert acc.parse_geolocation(falso) is None, f"{falso!r} quedó {acc.parse_geolocation(falso)}"


@pytest.mark.unit
def test_sin_empleado_activo_no_se_puede_iniciar_turno(accesos_no_api, mocker):
    """
    TB-270: require_active_employee debe detenerse con el error de que el
    usuario no tiene un empleado activo; con empleado activo lo regresa. Si
    deja pasar, alguien dado de baja abre la caseta.
    """
    acc = accesos_no_api
    user_id = acc.user["user_id"]

    mocker.patch.object(de(acc, "get_employee_data"), "get_employee_data", return_value={})
    with pytest.raises(Exception, match="no tiene un empleado activo"):
        acc.require_active_employee(user_id, USUARIO_GUARDIA["name"])

    mocker.patch.object(de(acc, "get_employee_data"), "get_employee_data", return_value=dict(EMPLEADO_GUARDIA))
    assert acc.require_active_employee(user_id, USUARIO_GUARDIA["name"]) == EMPLEADO_GUARDIA


@pytest.mark.unit
def test_guardia_sin_la_caseta_configurada_no_puede_iniciar_turno(accesos_no_api, mocker):
    """
    TB-271: con la caseta cerrada, un guardia que no tiene esa caseta en su
    configuración debe detenerse con el error de que no puede hacer check-in
    ahí, y no crear el turno. Si lo crea, abre una caseta que no le toca.
    """
    acc = accesos_no_api
    crear, sumar = checkin_simulado(acc, mocker, caseta_abierta=False)
    mocker.patch.object(de(acc, "get_users_by_location_area"), "get_users_by_location_area", return_value=[])

    with pytest.raises(Exception, match="no puede hacer check-in en la caseta"):
        acc.do_checkin(LOCATION, AREA, employee_list=[])
    crear.assert_not_called()
    sumar.assert_not_called()


@pytest.mark.unit
def test_guardia_con_turno_abierto_en_otra_caseta_no_puede_entrar(accesos_no_api, mocker):
    """
    TB-272: un guardia que ya tiene turno abierto ('in') en otra caseta debe
    detenerse con el error de que está registrado en otra caseta, y no crear
    el turno. Si entra, queda en dos casetas a la vez.
    """
    acc = accesos_no_api
    user_id = acc.user["user_id"]
    crear, sumar = checkin_simulado(acc, mocker, caseta_abierta=False)
    mocker.patch.object(
        de(acc, "get_users_by_location_area"), "get_users_by_location_area", return_value=[{"user_id": user_id}]
    )
    mocker.patch.object(acc, "get_employee_checkin_status", return_value={user_id: {"status": "in"}})

    with pytest.raises(Exception, match="registrados en otra caseta"):
        acc.do_checkin(LOCATION, AREA, employee_list=[])
    crear.assert_not_called()
    sumar.assert_not_called()


@pytest.mark.unit
def test_con_la_caseta_abierta_el_guardia_se_suma_al_turno(accesos_no_api, mocker):
    """
    TB-273: con la caseta ya abierta, do_checkin debe sumar al guardia al
    turno abierto y no crear otro. De los roles que manda el front, los de
    administración que el usuario no tiene asignados se descartan y los
    normales pasan tal cual. Si crea otro turno, la caseta queda con dos
    abiertos; si deja pasar el rol de admin, el guardia ve menús que no le
    tocan.
    """
    acc = accesos_no_api
    crear, sumar = checkin_simulado(acc, mocker, caseta_abierta=True)
    sumar.return_value = dict(GUARDADO_OK)
    mocker.patch.object(acc, "get_roles_usuario", return_value=[ROL_GUARDIA])
    mocker.patch.object(acc, "assign_unassigned_rondines_on_checkin")

    res = acc.do_checkin(LOCATION, AREA, employee_list=[], roles=[ROL_GUARDIA, ROL_ADMIN])

    assert res == GUARDADO_OK
    crear.assert_not_called()
    sumar.assert_called_once()
    assert sumar.call_args.args[1] == CHECKIN_ABIERTO["_id"], "Se sumó a otro turno"
    assert sumar.call_args.args[7] == [ROL_GUARDIA], f"Roles que se mandaron: {sumar.call_args.args[7]}"


def turno_guardado(acceso_obj):
    """Registro del turno abierto en la caseta con un guardia que sigue dentro."""
    f = acceso_obj.checkin_fields
    empleados = de(acceso_obj, "CONF_AREA_EMPLEADOS_CAT_OBJ_ID").CONF_AREA_EMPLEADOS_CAT_OBJ_ID
    apoyo = de(acceso_obj, "CONF_AREA_EMPLEADOS_AP_CAT_OBJ_ID").CONF_AREA_EMPLEADOS_AP_CAT_OBJ_ID
    return {
        "_id": CHECKIN_ABIERTO["_id"],
        "folio": "1-TURNO",
        "timezone": ZONA_TURNO,
        "answers": {
            empleados: {acceso_obj.f["location"]: LOCATION, acceso_obj.f["area"]: AREA},
            f["guard_group"]: [{
                apoyo: {acceso_obj.mf["id_usuario"]: [GUARDIA_ID]},
                f["checkin_status"]: ESTATUS_ENTRADA,
            }],
        },
    }


def checkout_simulado(acceso_obj, mocker, caseta_abierta=True):
    """
    Simula lo que do_checkout consulta antes de guardar: el usuario, la caseta
    y el turno. Regresa los mocks del guardado y de cerrar la asistencia.
    """
    mocker.patch.object(acceso_obj.lkf_api, "get_user_by_id", return_value=dict(USUARIO_GUARDIA))
    mocker.patch.object(acceso_obj, "is_boot_available", return_value=caseta_abierta)
    mocker.patch.object(acceso_obj, "get_record_by_id", return_value=turno_guardado(acceso_obj))
    mocker.patch.object(acceso_obj.lkf_api, "get_metadata", return_value={})
    guardar = mocker.patch.object(acceso_obj.lkf_api, "patch_record", return_value=dict(GUARDADO_OK))
    asistencia = mocker.patch.object(acceso_obj, "close_guards_attendance", return_value=ASISTENCIA_OK)
    return guardar, asistencia


@pytest.mark.unit
def test_cerrar_turno_sin_el_id_del_turno_da_error(accesos_no_api, mocker):
    """
    TB-274: sin checkin_id, do_checkout debe detenerse con el error de que no
    encontró un turno válido y no guardar nada. Si sigue, cierra un turno que
    no se sabe cuál es.
    """
    acc = accesos_no_api
    guardar, _ = checkout_simulado(acc, mocker)

    with pytest.raises(Exception, match="No encontramos un checking valido"):
        acc.do_checkout(checkin_id=None, location=LOCATION, area=AREA)
    guardar.assert_not_called()


@pytest.mark.unit
def test_cerrar_turno_con_la_caseta_cerrada_da_error(accesos_no_api, mocker):
    """
    TB-275: si la caseta ya está cerrada, do_checkout debe detenerse con el
    error de que no se puede cerrar sin haberla abierto y no guardar nada. Si
    guarda, el turno queda cerrado dos veces con fechas distintas.
    """
    acc = accesos_no_api
    guardar, _ = checkout_simulado(acc, mocker, caseta_abierta=False)

    with pytest.raises(Exception, match="sin antes haber hecho check-in"):
        acc.do_checkout(checkin_id=CHECKIN_ABIERTO["_id"], location=LOCATION, area=AREA)
    guardar.assert_not_called()


@pytest.mark.unit
def test_cierre_normal_deja_la_caseta_cerrada_y_cierra_la_asistencia(accesos_no_api, mocker):
    """
    TB-276: un cierre normal debe guardar la caseta 'cerrada', con fecha de
    cierre y tipo 'regular', marcar la salida del guardia que seguía dentro y
    cerrarle la asistencia. Si falta algo, la caseta sigue abierta o el
    guardia sigue con asistencia abierta. Quien cierra es el guardia que está
    dentro (si ya no está dentro, ver test_cierre_turno.py).
    """
    acc = accesos_no_api
    guardar, asistencia = checkout_simulado(acc, mocker)
    mocker.patch.dict(acc.user, {"user_id": GUARDIA_ID})

    res = acc.do_checkout(checkin_id=CHECKIN_ABIERTO["_id"], location=LOCATION, area=AREA)

    guardar.assert_called_once()
    assert guardar.call_args.kwargs["record_id"] == CHECKIN_ABIERTO["_id"]
    f = acc.checkin_fields
    answers = guardar.call_args.kwargs["data"]["answers"]
    assert answers[f["checkin_type"]] == "cerrada"
    assert answers.get(f["boot_checkout_date"]), "La caseta cerrada no tiene fecha de cierre"
    assert answers[f["forzar_cierre"]] == "regular"
    assert answers[f["guard_group"]][0][f["checkin_status"]] == ESTATUS_SALIDA
    assert asistencia.call_args.args[0] == [GUARDIA_ID], f"Se cerró la asistencia de {asistencia.call_args.args[0]}"
    assert res["registro_de_asistencia"] == ASISTENCIA_OK


@pytest.mark.unit
def test_cierre_forzado_se_guarda_como_forzado_con_quien_lo_cerro(accesos_no_api, mocker):
    """
    TB-277: con forzar, do_checkout debe guardar el tipo de cierre 'forzar' y
    en el comentario "Cerrado por: <nombre del usuario>". Si no, un cierre
    forzado no se distingue de uno normal ni se sabe quién lo hizo.
    """
    acc = accesos_no_api
    guardar, _ = checkout_simulado(acc, mocker)

    acc.do_checkout(checkin_id=CHECKIN_ABIERTO["_id"], location=LOCATION, area=AREA, forzar=True)

    guardar.assert_called_once()
    f = acc.checkin_fields
    answers = guardar.call_args.kwargs["data"]["answers"]
    assert answers[f["forzar_cierre"]] == "forzar"
    comentario = answers[f["commentario_checkin_caseta"]]
    assert f"Cerrado por: {USUARIO_GUARDIA['name']}" in comentario, f"El comentario quedó {comentario!r}"


@pytest.mark.unit
def test_poner_un_suplente_lo_guarda_en_el_turno(accesos_no_api, mocker):
    """
    TB-327: con el nombre del suplente, update_delete_suplente lo guarda en el
    folio del turno abierto del guardia. Si no se guarda, el reporte del turno
    no dice quién cubrió al guardia. Es el caso contrario de TB-278 (quitarlo).
    """
    acc = accesos_no_api
    usuario = acc.user.get("user_id")
    mocker.patch.object(acc, "get_employee_checkin_status", return_value={usuario: {"folio": FOLIO_TURNO}})
    guardar = mocker.patch.object(acc.lkf_api, "patch_multi_record", return_value=dict(GUARDADO_OK))

    acc.update_delete_suplente(SUPLENTE_NOMBRE)

    guardar.assert_called_once()
    assert guardar.call_args.kwargs["folios"] == [FOLIO_TURNO]
    assert guardar.call_args.kwargs["answers"] == {acc.checkin_fields["nombre_suplente"]: SUPLENTE_NOMBRE}
