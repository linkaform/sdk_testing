# coding: utf-8

"""
Armado de tareas, de quien llama y de lo que escribe cada acción para los unitarios de
Tareas. Todo sale de los campos de la clase (Tareas.fields...) y nada toca red ni Mongo.
"""

import json
from contextlib import contextmanager
from datetime import datetime

import pytest
import pytz
from bson import ObjectId

from ..data.tareas_data import (
    AHORA,
    CREADOR_ID,
    ID_TAREA,
    RESPONSABLE_ID,
    RESPONSABLE_NOMBRE,
    UBICACION,
    VERSION_GUARDADA,
    VERSION_NUEVA,
)

ZONA = pytz.timezone("America/Monterrey")


def ahora():
    """El "ahora" fijo de las pruebas, en la zona del usuario."""
    return ZONA.localize(datetime(*AHORA))


def tarea(svc, estatus="asignada", *, creador=CREADOR_ID, responsable=RESPONSABLE_ID,
          ubicacion=UBICACION, area=None, **campos):
    """Registro de Mongo de una tarea, como lo leería _get_record. `campos` son campos del form
    por su nombre en Tareas.fields (taken_at="2026-12-11 09:00:00", paused_seconds=600...)."""
    f, e, p = svc.fields, svc.employee_fields, svc.place_fields
    answers = {
        f["status"]: estatus,
        svc.emp_obj_id: {e["name"]: RESPONSABLE_NOMBRE, e["user_id"]: [responsable]},
        svc.areas_obj_id: {p["location"]: ubicacion, **({p["area"]: area} if area else {})},
    }
    answers.update({f[nombre]: valor for nombre, valor in campos.items()})
    return {
        "_id": ObjectId(ID_TAREA),
        "folio": "TA-00001",
        "created_by_id": creador,
        "updated_at": datetime(*VERSION_GUARDADA),
        "answers": answers,
    }


# Alcance de una ubicación (como lo arma Tareas._scope): si se puede escribir y en qué áreas
# (None = toda la ubicación).
SOLO_LECTURA = {"write": False, "areas": None}


def con_areas(*areas, escritura=True):
    """Alcance de una ubicación limitado a esas áreas."""
    return {"write": escritura, "areas": list(areas)}


def quien(*, user_id=CREADOR_ID, supervisor=False, admin=False, ubicaciones=(UBICACION,), alcance=None):
    """Quien llama, como lo arma _actor. `ubicaciones` son de escritura y sin límite de áreas;
    `alcance` ({ubicación: {"write": bool, "areas": None | [...]}}) suma otras o cambia esas."""
    scope = {ubicacion: {"write": True, "areas": None} for ubicacion in ubicaciones}
    scope.update(alcance or {})
    return {
        "user_id": user_id,
        "roles": [],
        "is_admin": admin,
        "is_supervisor": supervisor or admin,
        "locations": sorted(scope),
        "scope": scope,
    }


def leer(svc, mocker, registro, actor):
    """`actor` lee `registro`; la relación sale de _relation, como en producción. Se salta lo que
    decide _get_record (a quién deja entrar y si puede escribir): eso lo prueba leer_de_la_base."""
    rel = svc._relation(registro, actor)
    return mocker.patch.object(svc, "_get_record", return_value=(registro, actor, rel))


def leer_de_la_base(svc, mocker, registro, actor, roles_supervisores=()):
    """`actor` lee `registro` por el camino real de _get_record, con la base mockeada: así se
    prueba lo que _get_record decide (la visibilidad y si quien llama puede escribir). Deja lista
    la base con mongo()."""
    mongo(svc, roles_supervisores)
    base = svc.cr.find_one.side_effect

    def find_one(filtro, *args, **kwargs):
        if filtro.get("form_id") == svc.tareas_form and filtro.get("_id") == registro["_id"]:
            return registro
        return base(filtro, *args, **kwargs)

    svc.cr.find_one.side_effect = find_one
    mocker.patch.object(svc, "_actor", return_value=actor)


def reloj(svc, mocker):
    """Congela _now en AHORA para que las duraciones y las fechas sean deterministas."""
    return mocker.patch.object(svc, "_now", return_value=ahora())


def renglon_de_tipo(svc, tipo):
    """Renglón de "Tipos habilitados" de la configuración: {"tipo", "responsable" (user_id y name, o
    None) y "prioridad" (o None)}, como lo guarda LinkaForm."""
    e = svc.employee_fields
    fila = {svc.CONFIG_TYPE_FIELD: tipo["tipo"]}
    if tipo.get("responsable"):
        fila[svc.emp_obj_id] = {e["name"]: tipo["responsable"]["name"], e["user_id"]: [tipo["responsable"]["user_id"]]}
    if tipo.get("prioridad"):
        fila[svc.CONFIG_PRIORITY_FIELD] = tipo["prioridad"]
    if tipo.get("ubicacion"):
        fila[svc.areas_obj_id] = {svc.CONFIG_LOCATION_FIELD: [tipo["ubicacion"]]}
    return fila


def renglon_de_rol(svc, regla):
    """Renglón de "Roles supervisores": {"rol", "admin" (bool), "tipo" y "ubicacion" opcionales}."""
    fila = {svc.roles_obj_id: {svc.ROL_FIELD: [regla["rol"]]}}
    if regla.get("admin"):
        fila[svc.ADMIN_FIELD] = svc.ADMIN_YES
    if regla.get("tipo"):
        fila[svc.ROLE_TYPE_FIELD] = regla["tipo"]
    if regla.get("ubicacion"):
        fila[svc.ubicaciones_salidas_obj_id] = {svc.ROLE_LOCATION_FIELD: [regla["ubicacion"]]}
    return fila


def mongo(svc, roles_supervisores=(), roles_administradores=(), tipos=(), registros_anteriores=(), reglas=(),
          reglas_anteriores=()):
    """cr.find_one de la base: la configuración de Tareas (con esos roles supervisores, esos
    administradores, que son renglones con Administrador = Sí, y esos "Tipos habilitados", o sin
    registro si no hay ninguno) y, para cualquier otra búsqueda, la versión nueva de la tarea que
    lee _saved."""
    config = None
    respuestas = {}
    filas = [{svc.roles_obj_id: {svc.ROL_FIELD: [rol]}} for rol in roles_supervisores]
    filas += [{svc.roles_obj_id: {svc.ROL_FIELD: [rol]}, svc.ADMIN_FIELD: svc.ADMIN_YES}
              for rol in roles_administradores]
    filas += [renglon_de_rol(svc, regla) for regla in reglas]
    if filas:
        respuestas[svc.CONFIG_ROLES_GROUP] = filas
    if tipos:
        respuestas[svc.CONFIG_TYPES_GROUP] = [renglon_de_tipo(svc, tipo) for tipo in tipos]
    if respuestas:
        config = {"answers": respuestas}
    # Registros de configuración más viejos (del más nuevo al más antiguo): cada uno es una lista de
    # tipos, como `tipos`. Solo los lee _types_enabled, que junta los renglones de todos.
    viejos = [{"answers": {svc.CONFIG_TYPES_GROUP: [renglon_de_tipo(svc, t) for t in tipos_viejos]}}
              for tipos_viejos in registros_anteriores]
    viejos += [{"answers": {svc.CONFIG_ROLES_GROUP: [renglon_de_rol(svc, r) for r in reglas_viejas]}}
               for reglas_viejas in reglas_anteriores]
    svc.cr.find.return_value.sort.return_value = [r for r in [config, *viejos] if r]

    def find_one(filtro, *args, **kwargs):
        if filtro.get("form_id") == svc.config_form:
            return config
        return {"updated_at": datetime(*VERSION_NUEVA)}

    svc.cr.find_one.side_effect = find_one


def escritura(svc, mocker, roles_supervisores=()):
    """Intercepta lo que una acción guarda: regresa el mock de _patch (que en producción manda
    el registro completo a LinkaForm). Deja lista la base con mongo()."""
    mongo(svc, roles_supervisores)
    return mocker.patch.object(svc, "_patch")


def guardado(parche):
    """(answers, remove) con los que la acción llamó a _patch."""
    args, kwargs = parche.call_args
    return args[1], list(kwargs.get("remove", ()))


def renglones(svc, answers, previos=0):
    """Renglones nuevos del grupo Comentarios de lo guardado: evento, tipo, texto y detalle."""
    f = svc.fields
    out = []
    for fila in answers[f["comments"]][previos:]:
        detalle = fila.get(f["comment_detail"])
        out.append({
            "evento": fila.get(f["comment_event"]),
            "tipo": fila.get(f["comment_type"]),
            "texto": fila.get(f["comment_text"]),
            "detalle": json.loads(detalle) if detalle else None,
        })
    return out


@contextmanager
def rechaza(status_code, texto=None):
    """El servicio rechaza con ese código (y, si se pide, con ese texto en el mensaje).
    LKFException levanta un Exception cuyo texto es el JSON {"exception": {...}}."""
    with pytest.raises(Exception) as err:
        yield
    info = json.loads(str(err.value))["exception"]
    assert info["status_code"] == status_code, info
    if texto:
        assert texto in info["msg"][0], info["msg"]
