# coding: utf-8

"""Tareas: quién ve cada tarea y qué supervisa (creador, responsable y supervisor de la
ubicación), con los roles y las ubicaciones del usuario mockeados.
Specs operaciones-002, "Visibilidad" y "Supervisor".
"""

import pytest

from ..data.tareas_data import (
    CREADOR_ID,
    EXTRANO_ID,
    FORM_TAREAS,
    ID_TAREA,
    OTRA_UBICACION,
    RESPONSABLE_ID,
    SUPERVISOR_ID,
    UBICACION,
)
from .helpers import mongo, quien, tarea

pytestmark = pytest.mark.back("sanic")

CREADOR = {"creator": True, "executor": False, "supervisor": False}
EJECUTOR = {"creator": False, "executor": True, "supervisor": False}
SUPERVISOR = {"creator": False, "executor": False, "supervisor": True}
NADIE = {"creator": False, "executor": False, "supervisor": False}


@pytest.mark.unit
@pytest.mark.target("_relation")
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
    ],
    ids=[
        "creador", "responsable", "creador-y-responsable", "supervisor-de-la-ubicacion",
        "supervisor-de-otra-ubicacion", "supervisor-y-tarea-sin-ubicacion",
        "ubicacion-suya-pero-no-es-supervisor", "tercero",
    ],
)
def test_la_relacion_con_la_tarea_sale_del_creador_el_responsable_y_las_ubicaciones_que_supervisa(
    tareas, actor, registro, esperado
):
    """
    Spec 002, "Visibilidad": quien llama ve la tarea como creador (created_by_id del registro),
    como responsable (su Id de Usuario en el bloque Responsable) o como supervisor, y para serlo
    tiene que serlo (rol supervisor) y que la ubicación de la tarea sea una de las suyas. Un
    supervisor de otra ubicación, o de una tarea sin ubicación, no es supervisor de ella.

    Por qué importa: de esta relación salen el 403, los botones del panel y qué puede descartar
    cada quien; un supervisor que ve (o descarta) tareas de una ubicación ajena rompe el
    aislamiento entre plantas.
    """
    assert tareas._relation(tarea(tareas, "asignada", **registro), actor) == esperado


@pytest.mark.unit
@pytest.mark.target("_actor", "_supervisor_roles")
@pytest.mark.parametrize(
    "roles,es_admin,roles_configurados,es_supervisor",
    [
        (["Administrador"], True, (), True),
        (["Supervisor de Seguridad"], False, ("Supervisor de Seguridad",), True),
        (["SUPERVISOR de seguridad"], False, ("Supervisor de Seguridad",), True),
        (["Supervisión"], False, ("Supervision",), True),
        (["Guardia", "Supervisor de Seguridad"], False, ("Supervisor de Seguridad",), True),
        (["Guardia"], False, ("Supervisor de Seguridad",), False),
        (["Guardia"], False, (), False),
        ([], False, ("Supervisor de Seguridad",), False),
    ],
    ids=[
        "administrador-sin-configuracion", "rol-configurado", "mayusculas-no-importan",
        "acentos-no-importan", "uno-de-varios-roles", "rol-no-configurado",
        "cuenta-sin-roles-supervisores", "usuario-sin-roles",
    ],
)
def test_es_supervisor_quien_tiene_un_rol_marcado_en_la_configuracion_o_un_rol_administrativo(
    tareas, mocker, roles, es_admin, roles_configurados, es_supervisor
):
    """
    Spec 002, "Supervisor": es supervisor quien tiene, en su registro de Configuración de áreas
    y empleados, alguno de los roles de "Roles supervisores" de Configuración de Tareas (se
    comparan sin acentos ni mayúsculas), o un rol administrativo aunque su rol no esté en la
    configuración. Sin configuración nadie es supervisor, salvo un administrador. Sus ubicaciones
    salen de ese mismo registro y se regresan ordenadas.

    Por qué importa: la configuración es lo que la cuenta controla; si el rol no se reconoce
    (acentos, mayúsculas) nadie puede descartar, y si se reconociera de más, cualquiera podría.
    """
    mocker.patch.object(tareas.Employee, "get_ubicaciones_permitidas", return_value={UBICACION, OTRA_UBICACION})
    mocker.patch.object(tareas.Employee, "get_roles_usuario", return_value=roles)
    mocker.patch.object(tareas.Employee, "es_rol_administrativo", return_value=es_admin)
    mongo(tareas, roles_supervisores=roles_configurados)

    actor = tareas._actor()

    assert actor["is_supervisor"] is es_supervisor
    assert actor["is_admin"] is es_admin
    assert actor["user_id"] == CREADOR_ID
    assert actor["locations"] == sorted([UBICACION, OTRA_UBICACION])


@pytest.mark.unit
@pytest.mark.target("_get_record")
@pytest.mark.parametrize(
    "actor,esperado",
    [
        (quien(user_id=CREADOR_ID), CREADOR),
        (quien(user_id=RESPONSABLE_ID), EJECUTOR),
        (quien(user_id=SUPERVISOR_ID, supervisor=True), SUPERVISOR),
    ],
    ids=["creador", "responsable", "supervisor"],
)
def test_el_creador_el_responsable_y_el_supervisor_leen_la_tarea_con_su_relacion(tareas, mocker, actor, esperado):
    """
    _get_record es lo primero que hace toda lectura y toda acción: regresa el registro, quien
    llama y en qué calidad lo ve, para que las acciones decidan con eso. El creador, el
    responsable y el supervisor de la ubicación la leen; (un tercero recibe 403: ver
    test_unit_transiciones).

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
@pytest.mark.target("_visible_match")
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
