# coding: utf-8

"""
Datos de prueba para la sección Tareas (Operaciones > Tareas; script tareas_sdk.py
de Sanic, clase Tareas de lkf_addons.operaciones.app). Specs operaciones-001 y 002.
"""

FORM_TAREAS = 130010
EMP_OBJ_ID = "6b1c00000000000000000a01"
AREAS_OBJ_ID = "6b1c00000000000000000a02"
ROLES_OBJ_ID = "6b1c00000000000000000a03"

# Ids de la cuenta que la clase lee con lkm.* (propiedades): en las pruebas son fijos.
IDS_CUENTA = {
    "tareas_form": FORM_TAREAS,
    "config_form": 130011,
    "menus_form": 130012,
    "emp_obj_id": EMP_OBJ_ID,
    "areas_obj_id": AREAS_OBJ_ID,
    "roles_obj_id": ROLES_OBJ_ID,
    "menus_obj_id": "6b1c00000000000000000a04",
    "empleados_cat": {"id": 1, "obj_id": EMP_OBJ_ID},
    "specialties_cat": {"id": 2, "obj_id": "6b1c00000000000000000a05"},
}

# Quien llama: el usuario de la cuenta de pruebas (seguridad), que además creó la tarea.
CREADOR_ID = 10
USUARIO_SESION = {
    "user_id": CREADOR_ID,
    "username": "seguridad@linkaform.com",
    "name": "Emiliano Zapata",
    "timezone": "America/Monterrey",
}
RESPONSABLE_ID = 15823
RESPONSABLE_NOMBRE = "Pedro Parmo"
SUPERVISOR_ID = 20001
EXTRANO_ID = 99999
UBICACION = "Planta Monterrey"
OTRA_UBICACION = "Planta Durango"
AREA = "Andén 1"
OTRA_AREA = "Cuarto de bombas"
ID_TAREA = "6b1c2f044227bcc2a6b59656"

# Versión de la tarea: lo que Mongo guarda (UTC, milisegundos) y lo que get_tarea regresa y el
# front devuelve en cada escritura.
VERSION_GUARDADA = (2026, 12, 11, 17, 30, 15, 123000)
VERSION = "2026-12-11T17:30:15.123000Z"
VERSION_VIEJA = "2026-12-11T17:29:00.000000Z"
VERSION_NUEVA = (2026, 12, 11, 17, 31, 0, 0)
# "Ahora" de las pruebas, en la zona del usuario.
AHORA = (2026, 12, 11, 12, 0, 0)
HOY = "2026-12-11"
AYER = "2026-12-10"
MANANA = "2026-12-12"

ESTATUS = ["asignada", "en_progreso", "en_espera", "completada", "descartada"]
ACCIONES = ["start", "pause", "resume", "complete", "discard", "reassign"]

# Transiciones que la spec permite (acción, estatus desde el que se hace):
#   asignada    -> en_progreso (iniciar) | en_espera (pausar) | descartada (descartar)
#   en_progreso -> en_espera (pausar) | completada (completar) | descartada (descartar)
#                  | asignada (al reasignar)
#   en_espera   -> en_progreso (reanudar) | descartada (descartar)
#   completada y descartada son finales. Reasignar desde Asignada y En espera conserva el estatus.
TRANSICIONES_VALIDAS = [
    ("start", "asignada"),
    ("pause", "asignada"),
    ("pause", "en_progreso"),
    ("resume", "en_espera"),
    ("complete", "en_progreso"),
    ("discard", "asignada"),
    ("discard", "en_progreso"),
    ("discard", "en_espera"),
    ("reassign", "asignada"),
    ("reassign", "en_progreso"),
    ("reassign", "en_espera"),
]
TRANSICIONES_INVALIDAS = [
    (accion, estatus)
    for accion in ACCIONES
    for estatus in ESTATUS
    if (accion, estatus) not in TRANSICIONES_VALIDAS
]

# Tabla "Quién puede hacer qué" de la spec: acciones de cada relación con la tarea. Un tercero
# (ni creador, ni responsable, ni supervisor de la ubicación) no puede nada, y quien solo la ve
# (supervisor con permiso de solo lectura) tampoco.
ACCIONES_DEL_QUE_ENTRA = {"start", "pause", "resume", "complete", "reassign", "edit"}
PERMISOS = {
    "creador": ACCIONES_DEL_QUE_ENTRA,
    "ejecutor": ACCIONES_DEL_QUE_ENTRA,
    "supervisor": ACCIONES_DEL_QUE_ENTRA | {"discard"},
    "supervisor_solo_lectura": set(),
    "tercero": set(),
}
RELACIONES = {
    "creador": {"creator": True, "executor": False, "supervisor": False, "viewer": False},
    "ejecutor": {"creator": False, "executor": True, "supervisor": False, "viewer": False},
    "supervisor": {"creator": False, "executor": False, "supervisor": True, "viewer": False},
    "supervisor_solo_lectura": {"creator": False, "executor": False, "supervisor": False, "viewer": True},
    "tercero": {"creator": False, "executor": False, "supervisor": False, "viewer": False},
}
# Quién puede comentar (`can.comment`), en cualquier estatus: quien actúa sobre la tarea.
PUEDE_COMENTAR = {
    "creador": True,
    "ejecutor": True,
    "supervisor": True,
    "supervisor_solo_lectura": False,
    "tercero": False,
}
# Un estatus en el que cada acción sí aplica, para probar quién la puede hacer sin que el
# estatus la bloquee.
ESTATUS_DONDE_APLICA = {
    "start": "asignada",
    "pause": "asignada",
    "resume": "en_espera",
    "complete": "en_progreso",
    "discard": "asignada",
    "reassign": "asignada",
    "edit": "asignada",
}

# Motivos del catálogo de la spec.
MOTIVO_ESPERA = "compras"
MOTIVO_DESCARTE = "duplicada"
JUSTIFICACION = "Ya existe otra tarea con el mismo trabajo"
FOTOS_CIERRE = [
    {"name": "cierre-1.png", "url": "https://f001.backblazeb2.com/file/app-linkaform/cierre-1.png"},
    {"name": "cierre-2.png", "url": "https://f001.backblazeb2.com/file/app-linkaform/cierre-2.png"},
]
FOTO_SIN_HTTPS = [{"name": "cierre.png", "url": "http://servidor.local/cierre.png"}]
EMPLEADO_NUEVO = {"user_id": 20002, "name": "Juan Escutia", "email": "juan@linkaform.com", "username": "juan"}
