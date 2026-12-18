# coding: utf-8

"""Tareas: quién ve cada tarea y qué supervisa (creador, responsable y supervisor de la
ubicación, con su permiso y sus áreas), quién puede escribir y con qué credencial se leen los
catálogos, con los roles y las ubicaciones del usuario mockeados.
Specs operaciones-002, "Visibilidad", "Supervisor" y pasos 13 y 14.
"""

import pytest

from ..data.tareas_data import (
    AREA,
    CREADOR_ID,
    EMPLEADO_NUEVO,
    ESTATUS,
    EXTRANO_ID,
    FORM_TAREAS,
    ID_TAREA,
    JUSTIFICACION,
    MANANA,
    MOTIVO_DESCARTE,
    MOTIVO_ESPERA,
    OTRA_AREA,
    OTRA_UBICACION,
    PUEDE_COMENTAR,
    RELACIONES,
    RESPONSABLE_ID,
    SUPERVISOR_ID,
    UBICACION,
    VERSION,
)
from .helpers import (
    SOLO_LECTURA,
    con_areas,
    escritura,
    leer,
    leer_de_la_base,
    mongo,
    quien,
    rechaza,
    reloj,
    tarea,
)

pytestmark = pytest.mark.back("sanic")

CREADOR = {"creator": True, "executor": False, "supervisor": False, "viewer": False}
EJECUTOR = {"creator": False, "executor": True, "supervisor": False, "viewer": False}
SUPERVISOR = {"creator": False, "executor": False, "supervisor": True, "viewer": False}
VISOR = {"creator": False, "executor": False, "supervisor": False, "viewer": True}
NADIE = {"creator": False, "executor": False, "supervisor": False, "viewer": False}


def supervisor_de(alcance):
    """Un supervisor que no es creador ni responsable de la tarea, con ese alcance
    ({ubicación: {"write": bool, "areas": None | [...]}})."""
    return quien(user_id=SUPERVISOR_ID, supervisor=True, ubicaciones=(), alcance=alcance)


@pytest.mark.unit
@pytest.mark.target("_relation", "_supervision")
@pytest.mark.parametrize(
    "actor,registro,esperado",
    [
        (quien(user_id=CREADOR_ID), {}, CREADOR),
        (quien(user_id=RESPONSABLE_ID), {}, EJECUTOR),
        (quien(user_id=RESPONSABLE_ID), {"creador": RESPONSABLE_ID}, {**CREADOR, "executor": True}),
        (quien(user_id=SUPERVISOR_ID, supervisor=True), {}, SUPERVISOR),
        (quien(user_id=SUPERVISOR_ID, supervisor=True, ubicaciones=(OTRA_UBICACION,)), {}, NADIE),
        (quien(user_id=SUPERVISOR_ID, supervisor=True), {"ubicacion": ""}, NADIE),
        (quien(user_id=SUPERVISOR_ID, supervisor=False), {}, NADIE),
        (quien(user_id=EXTRANO_ID), {}, NADIE),
        (supervisor_de({UBICACION: SOLO_LECTURA}), {}, VISOR),
        (quien(user_id=CREADOR_ID, supervisor=True, ubicaciones=(), alcance={UBICACION: SOLO_LECTURA}),
         {}, {**CREADOR, "viewer": True}),
        (supervisor_de({UBICACION: con_areas(AREA)}), {"area": AREA}, SUPERVISOR),
        (supervisor_de({UBICACION: con_areas(AREA)}), {"area": OTRA_AREA}, NADIE),
        (supervisor_de({UBICACION: con_areas(AREA)}), {}, NADIE),
        (supervisor_de({UBICACION: con_areas(AREA, escritura=False)}), {"area": AREA}, VISOR),
        (supervisor_de({UBICACION: con_areas()}), {"area": AREA}, NADIE),
        (quien(user_id=CREADOR_ID, supervisor=True, ubicaciones=(), alcance={UBICACION: con_areas(AREA)}),
         {"area": OTRA_AREA}, CREADOR),
    ],
    ids=[
        "creador", "responsable", "creador-y-responsable", "supervisor-de-la-ubicacion",
        "supervisor-de-otra-ubicacion", "supervisor-y-tarea-sin-ubicacion",
        "ubicacion-suya-pero-no-es-supervisor", "tercero",
        "supervisor-de-solo-lectura-solo-ve", "creador-y-supervisor-de-solo-lectura",
        "areas-limitadas-tarea-en-su-area", "areas-limitadas-tarea-en-otra-area",
        "areas-limitadas-tarea-sin-area", "areas-limitadas-y-solo-lectura-solo-ve",
        "areas-limitadas-sin-ninguna", "creador-con-areas-limitadas-en-otra-area",
    ],
)
def test_la_relacion_con_la_tarea_sale_del_creador_el_responsable_y_lo_que_supervisa(
    tareas, actor, registro, esperado
):
    """
    Spec 002, "Visibilidad" y "Supervisor": quien llama ve la tarea como creador (created_by_id
    del registro), como responsable (su Id de Usuario en el bloque Responsable) o como supervisor.
    Para serlo tiene que tener el rol de supervisor y que la ubicación de la tarea sea una de las
    suyas; si en esa ubicación solo tiene permiso de lectura la supervisa solo para verla (viewer),
    y si tiene áreas limitadas solo supervisa las tareas de esas áreas (una tarea sin área solo
    entra en las ubicaciones sin límite de áreas). Ser creador o responsable no depende de nada de
    eso.

    Por qué importa: de esta relación salen el 403, los botones del panel y qué puede descartar
    cada quien; un supervisor que ve (o descarta) tareas de una ubicación o un área ajena, o que
    cambia donde solo puede leer, rompe el aislamiento entre plantas y áreas.
    """
    assert tareas._relation(tarea(tareas, "asignada", **registro), actor) == esperado


@pytest.mark.unit
@pytest.mark.target("_scope")
@pytest.mark.parametrize(
    "permiso,esperado",
    [
        ({"escritura": True, "sin_limite": True, "areas": []}, {"write": True, "areas": None}),
        ({"escritura": True, "sin_limite": False, "areas": [AREA, OTRA_AREA]},
         {"write": True, "areas": [AREA, OTRA_AREA]}),
        ({"escritura": False, "sin_limite": True, "areas": []}, {"write": False, "areas": None}),
        ({"escritura": False, "sin_limite": False, "areas": [AREA]}, {"write": False, "areas": [AREA]}),
        ({"escritura": True, "sin_limite": True, "areas": [AREA]}, {"write": True, "areas": None}),
        ({}, {"write": False, "areas": []}),
    ],
    ids=[
        "escritura-y-toda-la-ubicacion", "escritura-y-areas-limitadas", "solo-lectura-y-toda-la-ubicacion",
        "solo-lectura-y-areas-limitadas", "un-renglon-sin-area-gana-sobre-las-areas",
        "permiso-que-no-se-entiende-es-lo-mas-estricto",
    ],
)
def test_el_alcance_de_cada_ubicacion_sale_del_permiso_y_las_areas_que_entrega_employee(
    tareas, permiso, esperado
):
    """
    Spec 002, "Supervisor": de cada ubicación de su registro en Configuración de áreas y empleados
    salen dos límites, tal como los entrega get_ubicaciones_permitidas: `escritura` (falso solo si
    todos sus renglones de la ubicación son de solo lectura) y `sin_limite`/`areas` (un renglón
    sin área da toda la ubicación; si no, solo las áreas de sus renglones). Un permiso que no se
    entiende se toma por lo más estricto: sin escritura y sin ninguna área.

    Por qué importa: es la traducción de lo que configuró la cuenta a lo que Tareas hace cumplir;
    si `sin_limite` no ganara, un supervisor con un renglón de toda la ubicación vería menos de
    lo que le tocó, y si un permiso raro se leyera de más, un lector podría escribir.
    """
    assert tareas._scope({UBICACION: permiso}) == {UBICACION: esperado}


@pytest.mark.unit
@pytest.mark.target("_scope")
@pytest.mark.parametrize(
    "permiso,esperado",
    [
        ({"escritura": True, "sin_limite": False, "areas": [AREA]}, {"write": True, "areas": None}),
        ({"escritura": False, "sin_limite": False, "areas": [AREA]}, {"write": False, "areas": None}),
        ({"escritura": False, "sin_limite": True, "areas": []}, {"write": False, "areas": None}),
        ({}, {"write": False, "areas": None}),
    ],
    ids=["con-areas-y-escritura", "con-areas-y-solo-lectura", "sin-limite-y-solo-lectura", "permiso-que-no-se-entiende"],
)
def test_el_alcance_del_administrador_no_tiene_limite_de_areas_y_conserva_el_permiso(tareas, permiso, esperado):
    """
    Spec 002, paso 14: para un administrador todas las ubicaciones de su registro quedan sin límite
    de áreas (`areas` es None), pero el permiso de escritura sale de su registro igual que el de
    cualquier supervisor (y lo que no se entiende es sin escritura).

    Por qué importa: la exención es solo del límite de áreas; si arrastrara al permiso, un
    administrador con una ubicación en solo lectura podría cambiar lo que la cuenta le prohibió.
    """
    assert tareas._scope({UBICACION: permiso}, all_areas=True) == {UBICACION: esperado}


@pytest.mark.unit
@pytest.mark.target("_config_roles")
def test_la_configuracion_de_tareas_da_los_roles_supervisores_y_cuales_son_administradores(tareas):
    """
    Spec 002, "Supervisor" y paso 14: en Configuración de Tareas cada renglón de "Roles
    supervisores" es un rol supervisor, y los que traen Administrador = Sí son además
    administradores. Los nombres se comparan sin acentos ni mayúsculas; un renglón sin rol no
    cuenta, uno con Administrador = No o sin ese campo (los que se capturaron antes de que
    existiera) es solo supervisor, y sin registro no hay ninguno.

    Por qué importa: es lo único que decide quién es administrador; si un renglón viejo contara como
    administrador, o el nombre del rol se comparara mal, la exención de áreas llegaría a quien no debe.
    """
    config = {"answers": {tareas.CONFIG_ROLES_GROUP: [
        {tareas.roles_obj_id: {tareas.ROL_FIELD: ["Gerente"]}, tareas.ADMIN_FIELD: "no"},
        {tareas.roles_obj_id: {tareas.ROL_FIELD: ["Administración"]}, tareas.ADMIN_FIELD: "si"},
        {tareas.roles_obj_id: {tareas.ROL_FIELD: ["Jefe de Turno"]}},
        {tareas.roles_obj_id: {}},
    ]}}
    tareas.cr.find.return_value.sort.return_value = [config]

    assert tareas._config_roles() == ({"gerente", "administracion", "jefe de turno"}, {"administracion"})
    assert tareas._supervisor_roles() == {"gerente", "administracion", "jefe de turno"}

    mongo(tareas)
    assert tareas._config_roles() == (set(), set())


@pytest.mark.unit
@pytest.mark.target("_actor", "_config_roles", "_scope")
@pytest.mark.parametrize(
    "roles,supervisores,administradores,es_admin,es_supervisor",
    [
        (["Admin"], (), ("Admin",), True, True),
        (["ADMIN", "Guardia"], (), ("admin",), True, True),
        (["Administrador"], ("Supervisor de Seguridad",), (), False, False),
        (["Admin"], (), (), False, False),
        (["Supervisor de Seguridad"], ("Supervisor de Seguridad",), (), False, True),
        (["SUPERVISOR de seguridad"], ("Supervisor de Seguridad",), (), False, True),
        (["Supervisión"], ("Supervision",), (), False, True),
        (["Guardia", "Supervisor de Seguridad"], ("Supervisor de Seguridad",), (), False, True),
        (["Guardia"], ("Supervisor de Seguridad",), (), False, False),
        (["Guardia"], (), (), False, False),
        ([], ("Supervisor de Seguridad",), (), False, False),
    ],
    ids=[
        "rol-marcado-como-administrador", "administrador-sin-importar-mayusculas",
        "rol-llamado-administrador-sin-marcar-no-cuenta", "sin-configuracion-ni-el-admin-por-nombre-es-supervisor",
        "rol-supervisor", "mayusculas-no-importan", "acentos-no-importan", "uno-de-varios-roles",
        "rol-no-configurado", "cuenta-sin-roles-supervisores", "usuario-sin-roles",
    ],
)
def test_es_supervisor_quien_tiene_un_rol_de_la_configuracion_y_administrador_el_que_esta_marcado(
    tareas, mocker, roles, supervisores, administradores, es_admin, es_supervisor
):
    """
    Spec 002, "Supervisor" y paso 14: es supervisor quien tiene, en su registro de Configuración de
    áreas y empleados, alguno de los roles de "Roles supervisores" de Configuración de Tareas, y
    administrador quien tiene uno marcado con Administrador = Sí (que también es supervisor). Los
    nombres se comparan sin acentos ni mayúsculas. El texto del nombre no cuenta: un rol llamado
    "Administrador" que no está marcado es un rol más, y sin configuración nadie es supervisor.
    Sus ubicaciones salen de ese mismo registro y se regresan ordenadas, cada una con su alcance.

    Por qué importa: la configuración es lo que la cuenta controla; si el rol no se reconoce
    (acentos, mayúsculas) nadie puede descartar, y si se reconociera de más, cualquiera podría.
    """
    mocker.patch.object(tareas.Employee, "get_ubicaciones_permitidas", return_value={
        UBICACION: {"areas": [], "areas_default": [], "sin_limite": True, "es_default": True, "escritura": True},
        OTRA_UBICACION: {"areas": [AREA], "areas_default": [], "sin_limite": False, "es_default": False,
                         "escritura": False},
    })
    mocker.patch.object(tareas.Employee, "get_roles_usuario", return_value=roles)
    mongo(tareas, roles_supervisores=supervisores, roles_administradores=administradores)

    actor = tareas._actor()

    assert actor["is_supervisor"] is es_supervisor
    assert actor["is_admin"] is es_admin
    assert actor["user_id"] == CREADOR_ID
    assert actor["locations"] == sorted([UBICACION, OTRA_UBICACION])
    # El alcance trae el límite de áreas de cada quien; el administrador lo salta tarea por tarea
    # (ver _supervision), no aquí.
    assert actor["scope"] == {
        UBICACION: {"write": True, "areas": None},
        OTRA_UBICACION: {"write": False, "areas": [AREA]},
    }


@pytest.mark.unit
@pytest.mark.target("_actor", "_scope", "_supervision", "_relation")
def test_el_administrador_supervisa_todas_las_areas_de_sus_ubicaciones_pero_no_pasa_sobre_el_solo_lectura(
    tareas, mocker
):
    """
    Spec 002, paso 14: a quien tiene un rol marcado como administrador no le aplica el límite de
    áreas: supervisa y actúa en todas las áreas de sus ubicaciones, también en una tarea sin área.
    El permiso de solo lectura de una ubicación sí le aplica (la ve, no la cambia), y sus
    ubicaciones siguen siendo las de su registro. Un supervisor que no es administrador conserva
    sus áreas.

    Por qué importa: es la diferencia entre administrador y supervisor, y la que cuesta una
    tarea ajena si se aplica de más: la exención es del límite de áreas, no del permiso.
    """
    mocker.patch.object(tareas.Employee, "get_ubicaciones_permitidas", return_value={
        UBICACION: {"areas": [OTRA_AREA], "areas_default": [], "sin_limite": False, "es_default": False,
                    "escritura": True},
        OTRA_UBICACION: {"areas": [OTRA_AREA], "areas_default": [], "sin_limite": False, "es_default": False,
                         "escritura": False},
    })
    mocker.patch.object(tareas.Employee, "get_roles_usuario", return_value=["Admin"])
    tareas.user = {**tareas.user, "user_id": SUPERVISOR_ID}
    en_su_area = tarea(tareas, "asignada", area=OTRA_AREA)
    en_otra_area = tarea(tareas, "asignada", area=AREA)
    sin_area = tarea(tareas, "asignada")
    en_otra_ubicacion = tarea(tareas, "asignada", ubicacion="Planta Saltillo", area=AREA)
    solo_lectura = tarea(tareas, "asignada", ubicacion=OTRA_UBICACION, area=AREA)

    # Administrador: todas las áreas de las dos ubicaciones, con el permiso que tiene en cada una.
    mongo(tareas, roles_supervisores=(), roles_administradores=("Admin",))
    admin = tareas._actor()
    assert admin["is_admin"] is True
    assert admin["scope"] == {UBICACION: {"write": True, "areas": [OTRA_AREA]},
                              OTRA_UBICACION: {"write": False, "areas": [OTRA_AREA]}}
    assert tareas._relation(en_su_area, admin) == SUPERVISOR
    assert tareas._relation(en_otra_area, admin) == SUPERVISOR
    assert tareas._relation(sin_area, admin) == SUPERVISOR
    assert tareas._relation(solo_lectura, admin) == VISOR
    assert tareas._relation(en_otra_ubicacion, admin) == NADIE

    # El mismo rol como supervisor a secas: solo su área, y una tarea sin área no entra.
    mongo(tareas, roles_supervisores=("Admin",), roles_administradores=())
    supervisor = tareas._actor()
    assert supervisor["is_admin"] is False and supervisor["is_supervisor"] is True
    assert tareas._relation(en_su_area, supervisor) == SUPERVISOR
    assert tareas._relation(en_otra_area, supervisor) == NADIE
    assert tareas._relation(sin_area, supervisor) == NADIE


@pytest.mark.unit
@pytest.mark.target("_get_record")
@pytest.mark.parametrize(
    "actor,esperado",
    [
        (quien(user_id=CREADOR_ID), CREADOR),
        (quien(user_id=RESPONSABLE_ID), EJECUTOR),
        (quien(user_id=SUPERVISOR_ID, supervisor=True), SUPERVISOR),
        (supervisor_de({UBICACION: SOLO_LECTURA}), VISOR),
    ],
    ids=["creador", "responsable", "supervisor", "supervisor-de-solo-lectura"],
)
def test_el_creador_el_responsable_y_el_supervisor_leen_la_tarea_con_su_relacion(tareas, mocker, actor, esperado):
    """
    _get_record es lo primero que hace toda lectura y toda acción: regresa el registro, quien
    llama y en qué calidad lo ve, para que las acciones decidan con eso. El creador, el
    responsable y el supervisor de la ubicación la leen, y también el supervisor de solo lectura
    (que solo la ve); un tercero recibe 403 (ver test_unit_transiciones).

    Por qué importa: si la relación llega mal, el panel muestra (o esconde) botones que no tocan.
    """
    registro = tarea(tareas, "asignada")
    tareas.cr.find_one.side_effect = None
    tareas.cr.find_one.return_value = registro
    mocker.patch.object(tareas, "_actor", return_value=actor)

    leido, quien_llama, relacion = tareas._get_record(ID_TAREA)

    assert leido is registro and quien_llama is actor
    assert relacion == esperado


@pytest.mark.unit
@pytest.mark.target("_visible_match", "_supervised_clauses")
def test_las_tareas_que_ve_cada_quien_salen_de_las_suyas_y_las_de_las_ubicaciones_que_supervisa(tareas):
    """
    Spec 002, "Visibilidad" en la lista: se ven las tareas que la persona creó (created_by_id) y
    las que tiene a su cargo (Id de Usuario del responsable); además, si es supervisor, las de
    sus ubicaciones. Quien no es supervisor, o lo es pero no tiene ubicaciones, solo ve lo suyo.

    Por qué importa: es el filtro de Mongo de toda lista; uno de más muestra tareas ajenas y uno
    de menos hace desaparecer tareas que sí le corresponden.
    """
    ubicaciones = (UBICACION, OTRA_UBICACION)
    suyas = [{"created_by_id": SUPERVISOR_ID}, {tareas._executor_path(): SUPERVISOR_ID}]

    como_supervisor = tareas._visible_match(quien(user_id=SUPERVISOR_ID, supervisor=True, ubicaciones=ubicaciones))
    assert como_supervisor["form_id"] == FORM_TAREAS
    assert como_supervisor["deleted_at"] == {"$exists": False}
    assert como_supervisor["$or"] == suyas + [{tareas._loc_path(): {"$in": sorted(ubicaciones)}}]

    for actor in (
        quien(user_id=SUPERVISOR_ID, supervisor=False, ubicaciones=ubicaciones),
        quien(user_id=SUPERVISOR_ID, supervisor=True, ubicaciones=()),
    ):
        assert tareas._visible_match(actor)["$or"] == suyas


@pytest.mark.unit
@pytest.mark.target("_visible_match", "_supervised_clauses")
def test_un_supervisor_con_areas_limitadas_ve_de_esa_ubicacion_solo_las_de_sus_areas(tareas):
    """
    Spec 002, "Supervisor": en una ubicación con áreas limitadas el supervisor ve solo las tareas
    de esas áreas (y una tarea sin área no entra); en las ubicaciones sin límite, todas, y con
    permiso de solo lectura también ve (el permiso limita lo que cambia, no lo que lee). Una
    ubicación sin ninguna área no aporta nada.

    Por qué importa: es el filtro de Mongo de toda lista; si las áreas no se acotan, un supervisor
    de un área ve (y, con acciones, descarta) tareas de todo el edificio.
    """
    loc, area = tareas._loc_path(), tareas._area_path()
    suyas = [{"created_by_id": SUPERVISOR_ID}, {tareas._executor_path(): SUPERVISOR_ID}]
    actor = quien(
        user_id=SUPERVISOR_ID, supervisor=True, ubicaciones=(UBICACION,),
        alcance={
            OTRA_UBICACION: con_areas(OTRA_AREA, AREA, escritura=False),
            "Planta Guadalajara": SOLO_LECTURA,
            "Planta Saltillo": con_areas(),
        },
    )

    assert tareas._visible_match(actor)["$or"] == suyas + [
        {loc: {"$in": ["Planta Guadalajara", UBICACION]}},
        {loc: OTRA_UBICACION, area: {"$in": [OTRA_AREA, AREA]}},
    ]


@pytest.mark.unit
@pytest.mark.target("_can", "_acts")
@pytest.mark.parametrize("relacion", list(PUEDE_COMENTAR))
def test_comentar_lo_puede_quien_actua_sobre_la_tarea_en_cualquier_estatus_y_quien_solo_ve_no(tareas, relacion):
    """
    Spec 002, "Quién puede hacer qué": comentar lo pueden el creador, el responsable y el
    supervisor con escritura, también en una tarea cerrada (un comentario no cambia su estatus);
    el supervisor de solo lectura y un tercero no. `can.comment` es lo que el panel usa para
    mostrar u ocultar el cuadro de comentarios.

    Por qué importa: un cuadro de comentarios que siempre se rechaza con 403 es una pantalla
    rota para quien solo tiene permiso de lectura.
    """
    for estatus in ESTATUS:
        assert tareas._can(estatus, RELACIONES[relacion])["comment"] is PUEDE_COMENTAR[relacion], estatus


@pytest.mark.unit
@pytest.mark.target("get_tarea", "_can", "_detail")
def test_el_supervisor_de_solo_lectura_ve_la_tarea_pero_su_can_va_todo_en_falso(tareas, mocker):
    """
    Spec 002, "Supervisor": quien supervisa una ubicación solo con permiso de lectura abre la
    tarea (get_tarea responde) pero ninguna acción, ni editar ni comentar, le sale en `can`.

    Por qué importa: el panel pinta solo lo que `can` permite; si un lector recibiera una acción
    en true, la vería (y el backend la rechazaría con 403).
    """
    leer(tareas, mocker, tarea(tareas, "asignada"), supervisor_de({UBICACION: SOLO_LECTURA}))

    can = tareas.get_tarea(id=ID_TAREA)["tarea"]["can"]

    assert set(can) == {"start", "pause", "resume", "complete", "discard", "reassign", "edit", "comment"}
    assert not any(can.values()), can


ESCRITURAS = {
    "start_tarea": {},
    "pause_tarea": {"wait_reason": MOTIVO_ESPERA, "next_review": MANANA},
    "resume_tarea": {},
    "complete_tarea": {},
    "discard_tarea": {"discard_reason": MOTIVO_DESCARTE, "justification": JUSTIFICACION},
    "reassign_tarea": {"responsible": RESPONSABLE_ID},
    "update_tarea": {"title": "Otro título"},
    "add_comment": {"text": "Revisado en sitio"},
}


@pytest.mark.unit
@pytest.mark.target("_get_record", "_guard", "start_tarea", "pause_tarea", "resume_tarea", "complete_tarea",
                    "discard_tarea", "reassign_tarea", "update_tarea", "add_comment")
@pytest.mark.parametrize("metodo", list(ESCRITURAS))
def test_un_supervisor_de_solo_lectura_recibe_403_en_toda_escritura_y_no_cambia_nada(tareas, mocker, metodo):
    """
    Spec 002, "Supervisor": quien supervisa una ubicación solo con permiso de lectura ve sus
    tareas, pero iniciar, pausar, reanudar, completar, descartar, reasignar, editar y comentar se
    rechazan con 403 ("solo lectura") antes de revisar versión, estatus o datos, y sin escribir.

    Por qué importa: _patch escribe con el JWT de la cuenta, así que este rechazo es lo único que
    separa a quien solo lee de quien cambia; un método de escritura que se le escape deja a un
    lector cambiar tareas. Esta prueba recorre todos con el camino real de _get_record.
    """
    parche = escritura(tareas, mocker)
    reloj(tareas, mocker)
    leer_de_la_base(tareas, mocker, tarea(tareas, "en_progreso"), supervisor_de({UBICACION: SOLO_LECTURA}))

    with rechaza(403, "solo lectura"):
        getattr(tareas, metodo)(id=ID_TAREA, updated_at=VERSION, **ESCRITURAS[metodo])

    parche.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("_get_record", "_guard", "_not_supervisor", "start_tarea", "discard_tarea")
def test_el_creador_que_es_supervisor_de_solo_lectura_cambia_lo_suyo_pero_no_descarta(tareas, mocker):
    """
    Spec 002, "Supervisor": si quien solo lee la ubicación es además el creador de la tarea, esa
    relación sigue valiendo: puede iniciarla como cualquier creador. Descartar sigue siendo del
    supervisor con escritura, y el mensaje dice que es por el permiso de solo lectura.

    Por qué importa: un permiso de lectura no le quita a nadie lo que ya hizo suyo, pero tampoco
    le da por la puerta de atrás el poder de descartar.
    """
    parche = escritura(tareas, mocker, roles_supervisores=("Supervisor de Seguridad",))
    reloj(tareas, mocker)
    actor = quien(user_id=CREADOR_ID, supervisor=True, ubicaciones=(), alcance={UBICACION: SOLO_LECTURA})
    leer_de_la_base(tareas, mocker, tarea(tareas, "asignada"), actor, roles_supervisores=("Supervisor de Seguridad",))

    tareas.start_tarea(id=ID_TAREA, updated_at=VERSION)
    parche.assert_called_once()

    parche.reset_mock()
    with rechaza(403, "es de solo lectura: no puedes descartarla"):
        tareas.discard_tarea(id=ID_TAREA, updated_at=VERSION, discard_reason=MOTIVO_DESCARTE,
                             justification=JUSTIFICACION)
    parche.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("_may_use_account_jwt", "_config_roles")
@pytest.mark.parametrize(
    "con_key,roles,supervisores,administradores,esperado",
    [
        (True, ["Guardia"], (), (), True),
        (False, ["Admin"], (), ("Admin",), True),
        (False, ["Administrador"], (), ("Admin",), False),
        (False, ["Gerente"], ("Gerente",), ("Admin",), False),
        (False, ["Guardia"], (), ("Admin",), False),
        (False, [], (), (), False),
    ],
    ids=[
        "tiene-la-key", "administrador-marcado-sin-key", "rol-llamado-administrador-sin-marcar",
        "supervisor-que-no-es-administrador", "ni-key-ni-administrador", "sin-roles",
    ],
)
def test_la_credencial_de_la_cuenta_solo_se_presta_a_quien_tiene_la_key_o_es_administrador(
    tareas, mocker, con_key, roles, supervisores, administradores, esperado
):
    """
    Spec 002, pasos 13 y 14: Tareas lee los catálogos Empleados y Especialidades con la credencial
    de la cuenta, y solo en nombre de quien tiene la key `operaciones` o es administrador, es
    decir, tiene un rol que Configuración de Tareas marca con Administrador = Sí (no vale el texto
    "admin" en el nombre del rol).

    Por qué importa: esa credencial ve lo que el usuario no tiene compartido; prestarla a
    cualquiera que llegue a la ruta le entregaría el directorio de empleados de la cuenta.
    """
    mocker.patch.object(tareas, "_users_with_key", return_value={CREADOR_ID} if con_key else {RESPONSABLE_ID})
    mocker.patch.object(tareas.Employee, "get_roles_usuario", return_value=roles)
    mongo(tareas, roles_supervisores=supervisores, roles_administradores=administradores)

    assert type(tareas)._may_use_account_jwt(tareas) is esperado


@pytest.mark.unit
@pytest.mark.target("_catalog_rows")
@pytest.mark.parametrize("permitido", [True, False], ids=["con-key-o-administrador", "sin-key"])
def test_los_catalogos_se_leen_con_la_credencial_de_la_cuenta_solo_si_se_permite(tareas, permitido):
    """
    Spec 002, paso 13: quien puede usar la credencial de la cuenta lee el catálogo con ella
    (jwt_settings_key de la cuenta); quien no, lee con su propio JWT (sin ese argumento) y la
    plataforma decide qué ve. Una respuesta que no es una lista (error del catálogo) es vacía.

    Por qué importa: es el único punto por el que Tareas lee empleados y especialidades.
    """
    tareas._may_use_account_jwt.return_value = permitido
    tareas.lkf_api.search_catalog.return_value = [{"fila": 1}]

    assert tareas._catalog_rows(7, 50) == [{"fila": 1}]

    args, kwargs = tareas.lkf_api.search_catalog.call_args
    assert args[0] == 7
    assert kwargs.get("jwt_settings_key") == (tareas.JWT_CUENTA if permitido else None)

    tareas.lkf_api.search_catalog.return_value = {"error": "sin acceso", "status_code": 403}
    assert tareas._catalog_rows(7, 50) == []


@pytest.mark.unit
@pytest.mark.target("get_tarea_options")
def test_las_opciones_ofrecen_de_cada_empleado_solo_su_id_y_su_nombre(tareas, mocker):
    """
    Spec 002, paso 13: get_tarea_options regresa los empleados con la key como {user_id, name}.
    El correo se queda fuera: ninguna pantalla lo pide.

    Por qué importa: lo que sale por una opción que cualquiera con la ruta puede llamar es lo
    mínimo que el selector necesita.
    """
    mocker.patch.object(tareas, "_actor", return_value=quien(supervisor=True))
    mocker.patch.object(tareas.Location, "get_areas_por_uso", return_value={UBICACION: [AREA]})
    mocker.patch.object(tareas, "_employees", return_value=[EMPLEADO_NUEVO])
    mocker.patch.object(tareas, "_specialties", return_value=["Eléctrico"])

    opciones = tareas.get_tarea_options()

    assert opciones["users"] == [{"user_id": EMPLEADO_NUEVO["user_id"], "name": EMPLEADO_NUEVO["name"]}]


def _como_actor(tareas, mocker, roles, **config):
    """El actor `_actor()` de un usuario con esos roles, en dos ubicaciones: Planta con áreas limitadas
    (solo OTRA_AREA) y Otra con áreas limitadas, las dos con escritura."""
    mocker.patch.object(tareas.Employee, "get_ubicaciones_permitidas", return_value={
        UBICACION: {"areas": [OTRA_AREA], "areas_default": [], "sin_limite": False, "es_default": False,
                    "escritura": True},
        OTRA_UBICACION: {"areas": [OTRA_AREA], "areas_default": [], "sin_limite": False, "es_default": False,
                         "escritura": True},
    })
    mocker.patch.object(tareas.Employee, "get_roles_usuario", return_value=roles)
    tareas.user = {**tareas.user, "user_id": SUPERVISOR_ID}
    mongo(tareas, **config)
    return tareas._actor()


@pytest.mark.unit
@pytest.mark.target("_config_role_rules", "_applicable_rules", "_supervision", "_relation", "_actor")
def test_un_rol_es_administrador_solo_para_el_tipo_donde_esta_marcado(tareas, mocker):
    """
    Un renglón de "Roles supervisores" puede traer Tipo: el rol solo aplica a ese tipo de tarea.
    Si Rondinero es administrador de Investigación y para Análisis de zona solo supervisor, quita el
    límite de áreas en las investigaciones y lo conserva en las demás.

    Por qué importa: cada tipo puede tener otro administrador; que el rol sea administrador en uno
    no lo vuelve administrador de todos.
    """
    actor = _como_actor(tareas, mocker, ["Rondinero"], reglas=[
        {"rol": "Rondinero", "admin": True, "tipo": "investigacion"},
        {"rol": "Rondinero", "tipo": "analisis_zona"},
    ])
    assert actor["is_supervisor"] is True and actor["is_admin"] is True

    en_otra_area = {"investigacion": tarea(tareas, "asignada", area=AREA, type="investigacion"),
                    "analisis_zona": tarea(tareas, "asignada", area=AREA, type="analisis_zona"),
                    "otro": tarea(tareas, "asignada", area=AREA, type="otro")}
    # Admin de investigación: el área AREA no es de su alcance y aun así la supervisa.
    assert tareas._relation(en_otra_area["investigacion"], actor) == SUPERVISOR
    # De análisis de zona es solo supervisor: su límite de áreas sí aplica.
    assert tareas._relation(en_otra_area["analisis_zona"], actor) == NADIE
    # Un tipo sin renglón no lo supervisa.
    assert tareas._relation(en_otra_area["otro"], actor) == NADIE
    # Y en su área, supervisor de ambos.
    en_su_area = tarea(tareas, "asignada", area=OTRA_AREA, type="analisis_zona")
    assert tareas._relation(en_su_area, actor) == SUPERVISOR


@pytest.mark.unit
@pytest.mark.target("_config_role_rules", "_applicable_rules", "_supervision", "_relation")
def test_un_rol_con_ubicacion_solo_aplica_en_esa_ubicacion(tareas, mocker):
    """
    Un renglón de rol con Ubicación solo vale en esa ubicación (sin acentos ni mayúsculas); sin
    ubicación vale en todas. Así el mismo rol puede ser administrador en una oficina y supervisor
    en otra.

    Por qué importa: la ubicación acota hasta dónde llega el permiso de administrador.
    """
    actor = _como_actor(tareas, mocker, ["Gerente"], reglas=[
        {"rol": "Gerente", "admin": True, "ubicacion": UBICACION.upper()},
        {"rol": "Gerente"},
    ])
    aqui = tarea(tareas, "asignada", area=AREA)
    alla = tarea(tareas, "asignada", ubicacion=OTRA_UBICACION, area=AREA)
    assert tareas._relation(aqui, actor) == SUPERVISOR  # administrador aquí: sin límite de áreas
    assert tareas._relation(alla, actor) == NADIE  # supervisor allá: solo su área


@pytest.mark.unit
@pytest.mark.target("_config_role_rules", "_config_records_answers")
def test_los_roles_se_resuelven_por_renglon_del_registro_mas_reciente(tareas):
    """
    Los renglones de "Roles supervisores" se juntan de todos los registros: para cada (rol, tipo,
    ubicación) manda el del registro más reciente. Quitar un rol del último registro cae al anterior, y
    uno que el último cambia de administrador a no, queda como no.

    Por qué importa: dos registros de configuración no se pisan completos.
    """
    mongo(tareas,
          reglas=[{"rol": "Gerente"}],
          reglas_anteriores=[[{"rol": "Gerente", "admin": True}, {"rol": "Rondinero", "admin": True}]])
    rules = {r["role"]: r for r in tareas._config_role_rules()}
    assert rules["gerente"]["admin"] is False  # manda el registro nuevo
    assert rules["rondinero"]["admin"] is True  # solo está en el anterior


@pytest.mark.unit
@pytest.mark.target("_supervised_clauses", "_actor_rules")
def test_el_filtro_de_la_lista_de_un_supervisor_respeta_tipo_y_administrador(tareas, mocker):
    """
    La lista de un supervisor trae lo que supervisa: un rol con Tipo solo cubre las tareas de ese tipo,
    y donde es administrador no lleva el límite de áreas. Un rol sin Tipo cubre todos (sin filtro de
    tipo, como antes).

    Por qué importa: la lista y el permiso de cada tarea deben decir lo mismo.
    """
    ruta_tipo = f"answers.{tareas.fields['type']}"
    solo_tipo = _como_actor(tareas, mocker, ["Rondinero"], reglas=[
        {"rol": "Rondinero", "admin": True, "tipo": "correctiva"}])
    assert tareas._supervised_clauses(solo_tipo) == [
        {tareas._loc_path(): {"$in": sorted([UBICACION, OTRA_UBICACION])}, ruta_tipo: {"$in": ["correctiva"]}}]

    todos = _como_actor(tareas, mocker, ["Gerente"], reglas=[{"rol": "Gerente"}])
    assert tareas._supervised_clauses(todos) == [
        {tareas._loc_path(): lugar, tareas._area_path(): {"$in": [OTRA_AREA]}}
        for lugar in sorted([UBICACION, OTRA_UBICACION])]


@pytest.mark.unit
@pytest.mark.target("_applicable_rules", "_supervision", "_relation")
def test_la_regla_de_un_rol_en_una_ubicacion_gana_sobre_la_del_mismo_rol_sin_ubicacion(tareas, mocker):
    """
    Con varios roles, de cada uno manda la regla más específica que aplica a la tarea: tipo y
    ubicación, luego el tipo sin ubicación. Guardia es administrador en general pero en esa ubicación
    no; Supervisor de Seguridad es administrador en esa ubicación. Basta que un rol suyo sea
    administrador donde aplica para serlo en esa tarea.

    Por qué importa: la excepción de una ubicación no debe perderse por la regla general del rol.
    """
    reglas = [
        {"rol": "Guardia", "admin": True},
        {"rol": "Guardia", "ubicacion": UBICACION},
        {"rol": "Supervisor de Seguridad", "admin": True, "ubicacion": UBICACION},
    ]
    en_otra_area = tarea(tareas, "asignada", area=AREA)
    en_otra_ubicacion = tarea(tareas, "asignada", ubicacion=OTRA_UBICACION, area=AREA)

    guardia = _como_actor(tareas, mocker, ["Guardia"], reglas=reglas)
    assert tareas._relation(en_otra_area, guardia) == NADIE  # aquí Guardia no es administrador
    assert tareas._relation(en_otra_ubicacion, guardia) == SUPERVISOR  # en las demás sí

    jefe = _como_actor(tareas, mocker, ["Supervisor de Seguridad"], reglas=reglas)
    assert tareas._relation(en_otra_area, jefe) == SUPERVISOR

    ambos = _como_actor(tareas, mocker, ["Guardia", "Supervisor de Seguridad"], reglas=reglas)
    assert tareas._relation(en_otra_area, ambos) == SUPERVISOR
