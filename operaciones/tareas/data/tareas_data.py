# coding: utf-8

"""
Datos de prueba para la sección Tareas (Operaciones > Tareas; script tareas_sdk.py
de Sanic, clase Tareas de lkf_addons.operaciones.app). Specs operaciones-001 y 002.
"""

FORM_TAREAS = 130010
EMP_OBJ_ID = "6b1c00000000000000000a01"
AREAS_OBJ_ID = "6b1c00000000000000000a02"
ROLES_OBJ_ID = "6b1c00000000000000000a03"
UBICACIONES_SALIDAS_OBJ_ID = "6b1c00000000000000000a06"

# Ids de la cuenta que la clase lee con lkm.* (propiedades): en las pruebas son fijos.
IDS_CUENTA = {
    "tareas_form": FORM_TAREAS,
    "config_form": 130011,
    "menus_form": 130012,
    "emp_obj_id": EMP_OBJ_ID,
    "areas_obj_id": AREAS_OBJ_ID,
    "roles_obj_id": ROLES_OBJ_ID,
    "ubicaciones_salidas_obj_id": UBICACIONES_SALIDAS_OBJ_ID,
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

# Lo que Tareas ofrecía antes de la spec 013 y no debe cambiar al sumar los tipos con campos
# propios: los tipos base, las llaves de facet y las etiquetas de lo que edita update_tarea. Se
# escribe aparte para que lo esperado no salga del código que se prueba.
TIPOS_BASE = [("tarea", "Tarea"), ("correctiva", "Correctiva"), ("preventiva", "Preventiva")]
FACETS_DE_SIEMPRE = (
    "status", "priority", "responsible", "creator", "overdue", "folio", "title", "search",
    "type", "location", "area", "specialty",
)
# Spec 013: la llave de filtro que suman los campos propios (el Estado busca en los tres estados).
FACETS_PROPIOS = ("state",)
ETIQUETAS_DE_EDICION = {
    "title": "Título", "description": "Descripción", "root_cause": "Causa raíz", "type": "Tipo",
    "priority": "Prioridad", "due_date": "Fecha compromiso", "location": "Ubicación", "area": "Área",
    "specialty": "Especialidad", "photos": "Fotos", "evidences": "Evidencias",
}

# Spec 013: los 32 estados como vienen en el Excel del cliente (ya sin el " <<" del final), los
# tipos de solicitud con su juego de campos y los campos propios de cada juego, con los tipos que
# los exigen (en la forma todos son opcionales).
ESTADOS_MX = [
    "Aguascalientes", "Baja California", "Baja California Sur", "Campeche", "Chiapas", "Chihuahua",
    "Ciudad de México", "Coahuila", "Colima", "Durango", "Estado de México", "Guanajuato",
    "Guerrero", "Hidalgo", "Jalisco", "Michoacán", "Morelos", "Nayarit", "Nuevo León", "Oaxaca",
    "Puebla", "Querétaro", "Quintana Roo", "San Luis Potosí", "Sinaloa", "Sonora", "Tabasco",
    "Tamaulipas", "Tlaxcala", "Veracruz", "Yucatán", "Zacatecas",
]
MOTIVOS_DE_VIAJE = [("trabajo", "Trabajo"), ("personal", "Personal"), ("otro", "Otro")]
TIPOS_DE_SOLICITUD = {
    "investigacion": ("Investigación", "investigation"),
    "otro": ("Otro", "investigation"),
    "analisis_zona": ("Análisis de zona", "trip"),
    "analisis_carretero": ("Análisis carretero", "trip"),
}
JUEGOS_DE_CAMPOS = {
    "investigation": ["occurrence_state", "claim", "affected"],
    "trip": ["origin_state", "destination_state", "trip_start", "trip_end", "trip_reason"],
}
OBLIGATORIOS_POR_CAMPO = {
    "occurrence_state": {"investigacion"},
    "claim": {"investigacion"},
    "affected": set(),
    "origin_state": {"analisis_zona", "analisis_carretero"},
    "destination_state": {"analisis_zona", "analisis_carretero"},
    "trip_start": {"analisis_zona", "analisis_carretero"},
    "trip_end": {"analisis_zona", "analisis_carretero"},
    "trip_reason": {"analisis_zona", "analisis_carretero"},
}

# Spec 013, las formas Tareas y Configuración de Tareas: de cada campo propio su tipo de campo y su
# etiqueta en la forma, los siete valores de Tipo y las prioridades. Se escriben aparte de los XML y
# de app.py para que ninguno de los dos sea la fuente de lo que se prueba.
CAMPOS_PROPIOS_EN_LA_FORMA = {
    "occurrence_state": ("select", "Estado de ocurrencia"),
    "claim": ("text", "Siniestro"),
    "affected": ("text", "Afectado"),
    "origin_state": ("select", "Estado origen"),
    "destination_state": ("select", "Estado destino"),
    "trip_start": ("date", "Fecha inicio de viaje"),
    "trip_end": ("date", "Fecha término de viaje"),
    "trip_reason": ("radio", "Motivo de viaje"),
}
ARCHIVOS_DE_CIERRE_EN_LA_FORMA = ("closing_files", "files", "Archivos de cierre")
TIPOS_EN_LA_FORMA = TIPOS_BASE + [(llave, etiqueta) for llave, (etiqueta, _) in TIPOS_DE_SOLICITUD.items()]
PRIORIDADES = [("baja", "Baja"), ("media", "Media"), ("alta", "Alta"), ("critica", "Crítica")]

# Spec 013, solicitudes de apoyo de Seguridad: el responsable por defecto de los tipos que habilita la
# cuenta, lo que se habilita en Configuración de Tareas (la prioridad de Análisis carretero queda
# vacía: Media) y una solicitud de cada tipo con el título y la prioridad que deben salir.
RESPONSABLE_POR_DEFECTO = {"user_id": 20003, "name": "Elena Poniatowska", "email": "elena@linkaform.com",
                           "username": "elena"}
TIPOS_HABILITADOS = [
    {"tipo": "investigacion", "responsable": RESPONSABLE_POR_DEFECTO, "prioridad": "alta"},
    {"tipo": "otro", "responsable": RESPONSABLE_POR_DEFECTO, "prioridad": "baja"},
    {"tipo": "analisis_zona", "responsable": RESPONSABLE_POR_DEFECTO, "prioridad": "media"},
    {"tipo": "analisis_carretero", "responsable": RESPONSABLE_POR_DEFECTO},
]
SOLICITUDES = {
    "investigacion": {
        "datos": {
            "description": "Se perdió una unidad con carga",
            "extra": {"occurrence_state": "Nuevo León", "claim": "SIN-2026-114", "affected": "Transportes del Norte"},
        },
        "titulo": f"Investigación · SIN-2026-114 · {UBICACION}",
        "prioridad": "alta",
    },
    "otro": {
        "datos": {"description": "Apoyo con la revisión de un contrato", "extra": {"affected": "Proveedor Acme"}},
        "titulo": f"Solicitud de apoyo · {UBICACION}",
        "prioridad": "baja",
    },
    "analisis_zona": {
        "datos": {
            "description": "Revisar la zona antes del viaje del equipo",
            "extra": {"origin_state": "Nuevo León", "destination_state": "Tamaulipas",
                      "trip_start": "2026-12-20", "trip_end": "2026-12-22", "trip_reason": "trabajo"},
        },
        "titulo": "Análisis de zona · Nuevo León → Tamaulipas",
        "prioridad": "media",
    },
    "analisis_carretero": {
        "datos": {
            "description": "Revisar la carretera de regreso",
            "extra": {"origin_state": "Jalisco", "destination_state": "Nuevo León",
                      "trip_start": "2026-12-22", "trip_end": "2026-12-23", "trip_reason": "personal"},
        },
        "titulo": "Análisis carretero · Jalisco → Nuevo León",
        "prioridad": "media",
    },
}
INFORME_DE_CIERRE = [
    {"name": "informe.pdf", "url": "https://f001.backblazeb2.com/file/app-linkaform/informe.pdf"},
]

# Spec 013, "Permisos de una solicitud": lo que hace cada relación con una solicitud. Quien solo es el
# creador (el solicitante, la oficina) únicamente edita (mientras está Asignada) y comenta; el resto de las
# relaciones, igual que con una tarea.
PERMISOS_DE_SOLICITUD = {**PERMISOS, "creador": {"edit"}}
# Quien además de crearla la tiene a su cargo o la supervisa rige por esa relación.
RELACIONES_DEL_CREADOR_QUE_ADEMAS_ATIENDE = {
    "creador_y_responsable": {"creator": True, "executor": True, "supervisor": False, "viewer": False},
    "creador_y_supervisor": {"creator": True, "executor": False, "supervisor": True, "viewer": False},
    "creador_y_supervisor_de_solo_lectura": {"creator": True, "executor": False, "supervisor": False, "viewer": True},
}
PERMISOS_DEL_CREADOR_QUE_ADEMAS_ATIENDE = {
    "creador_y_responsable": ACCIONES_DEL_QUE_ENTRA,
    "creador_y_supervisor": ACCIONES_DEL_QUE_ENTRA | {"discard"},
    "creador_y_supervisor_de_solo_lectura": {"edit"},
}
