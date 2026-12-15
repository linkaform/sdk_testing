# coding: utf-8

"""
Datos de prueba para la sección Pases de Entrada (+ Nuevo Pase y las
pestañas Activos, Por autorizar, En Proceso y Todos de la lista de pases).
"""

import copy

from .datos_base import (  # noqa: F401
    LOCATION,
    PASE_ACCESO_BASE,
    FOTO_VALIDA,
    IDENTIFICACION_VALIDA,
)

# Pase con el payload que arma el front al guardar + Nuevo Pase
# (pase-entrada/page.tsx → add-pass-modal.tsx). Las fechas se llenan en el
# fixture. auto_activacion "no" = el guardia apagó "Activar pase por defecto";
# sin habilitar_fotografia/identificacion = la ubicación no pide foto ni
# identificación (el front no manda esas llaves).
PASE_NUEVO = copy.deepcopy(PASE_ACCESO_BASE)
PASE_NUEVO.update({
    "nombre": "Prueba pases de entrada",
    "email": "pruebas.pases_entrada@clave10.com",
    "descripcion": "test pases_entrada",
    "comentarios": [],
    "enviar_correo_pre_registro": [],
    "auto_activacion": "no",
    "acompanantes": 0,
    "acompanantes_grupo": [],
})

# + Nuevo Pase con los toggles del formulario (pase-entrada/page.tsx). El front
# manda auto_activacion solo si la ubicación permite "Activar pase por
# defecto", y habilitar_fotografia/identificacion ("sí"/"no", con acento) solo
# si la ubicación pide ese dato; el admin puede apagarlos. Sin foto ni
# identificación: el front solo las captura con la auto activación prendida.
PASE_AUTO_ACTIVACION = copy.deepcopy(PASE_NUEVO)
PASE_AUTO_ACTIVACION.update({
    "auto_activacion": "sí",
    "habilitar_fotografia": "sí",
    "habilitar_identificacion": "sí",
})

PASE_SIN_REQUISITOS = copy.deepcopy(PASE_NUEVO)
PASE_SIN_REQUISITOS.update({
    "habilitar_fotografia": "no",
    "habilitar_identificacion": "no",
})

PASE_PIDE_FOTO_E_IDENTIFICACION = copy.deepcopy(PASE_NUEVO)
PASE_PIDE_FOTO_E_IDENTIFICACION.update({
    "habilitar_fotografia": "sí",
    "habilitar_identificacion": "sí",
})

# Configuración de la ubicación que pide + Nuevo Pase al elegir la ubicación
# (useGetConfSeguridad → get_config_modulo_seguridad).
LLAVES_CONFIG_UBICACION = {
    "ubicaciones",
    "ubicaciones_info",
    "requerimientos",
    "envios",
    "tipos",
    "condiciones_servicio",
    "permisos_certificaciones",
    "logotipo_pase",
    "auto_activacion",
    "acompanantes_requeridos",
    "empresa",
}
LLAVES_LISTA_CONFIG = ("requerimientos", "envios", "tipos")
REQUERIMIENTOS_VALIDOS = {"fotografia", "identificacion"}
VALORES_SI_NO = {"sí", "no"}

# Pestañas de la lista de pases (tab_status de get_my_pases, pases/page.tsx).
TAB_EN_PROCESO = "en_proceso"
TAB_ACTIVOS = "activos"
TAB_POR_AUTORIZAR = "por_autorizar"
TAB_TODOS = ""
ESTATUS_PROCESO = "proceso"
ESTATUS_ACTIVO = "activo"
ESTATUS_POR_AUTORIZAR = "por_autorizar"

# Registros por página al consultar la lista de pases filtrada por nombre.
LIMITE_LISTA = 50

# Lo que manda el visitante al completar su pase: lo arma el modal de
# confirmación de pase-update (add-pass-modal-2.tsx → update_pass), que pasa
# los avisos a "sí"/"no". El formulario obliga a aceptar el de privacidad; los
# de datos personales y reglas de acceso no se llenan en esa pantalla. nombre,
# email y teléfono se llenan en el test con los del pase.
PASE_COMPLETAR = {
    "grupo_vehiculos": [],
    "grupo_equipos": [],
    "equipo_vehiculo_acompanante": [],
    "status_pase": "Activo",
    "walkin_fotografia": FOTO_VALIDA,
    "walkin_identificacion": IDENTIFICACION_VALIDA,
    "acepto_aviso_privacidad": "sí",
    "acepto_aviso_datos_personales": "no",
    "acepto_reglas_acceso": "no",
    "conservar_datos_por": "3 meses",
    "acompanantes": 0,
    "grupo_acompanantes": [],
}

# Editar el pase completo (tabla de pases → update-full-pass.tsx →
# add-pass-modal-update.tsx → update_full_pass). Cambios que hace el guardia
# en el formulario: nombre, empresa y fechas (días desde hoy). La fecha
# "hasta" de un rango la guarda el front como fin del día.
EDICION_NOMBRE_SUFIJO = " editado"
EDICION_EMPRESA = "Clave10 Editada"
EDICION_DIAS_DESDE = 1
EDICION_DIAS_HASTA = 10
EDICION_HORA_HASTA = "23:59:59"
LINK_PASE_UPDATE = "https://web.clave10.com/dashboard/pase-update"

# Acompañantes del titular en + Nuevo Pase (add-pass-modal.tsx manda nombre,
# email y teléfono de cada uno). El backend crea un pase en proceso por cada
# uno y lo liga al titular en acompanantes_grupo.
ACOMPANANTES_PASE = [
    {
        "nombre": "Acompañante Uno pases_entrada",
        "email": "acompanante.uno.pases_entrada@clave10.com",
        "telefono": "8110000011",
    },
    {
        "nombre": "Acompañante Dos pases_entrada",
        "email": "acompanante.dos.pases_entrada@clave10.com",
        "telefono": "8110000012",
    },
]

# Pase de auto registro: el visitante se registra solo desde el link público
# (registro-ingreso → add-pass-create-modal.tsx → create_access_pass). Trae
# foto e identificación, pero el backend no lo auto-autoriza, así que queda
# completo y sin autorizar. Sin fechas (el backend usa hoy). visita_a se llena
# en el fixture con el email del usuario de la cuenta (el anfitrión). En auto
# registro el teléfono va con 10 dígitos, sin lada internacional.
PASE_AUTO_REGISTRO = {
    "ubicaciones": [LOCATION],
    "nombre": "Prueba auto registro pases",
    "perfil_pase": "Walkin",
    "telefono": "8110000099",
    "visita_a": {},
    "email": "pruebas.auto_registro@clave10.com",
    "empresa": "Clave10",
    "foto": FOTO_VALIDA,
    "identificacion": IDENTIFICACION_VALIDA,
    "equipos": [],
    "vehiculos": [],
    "motivo": "Prueba pases de entrada",
    "created_from": "auto_registro",
    "acepto_aviso_privacidad": "true",
    "conservar_datos_por": "3 meses",
    "firma_reglas_de_acceso": {"file_url": "", "file_name": ""},
    "acepto_reglas_ingreso": "false",
}

# Paginación y buscador de la lista de pases (pases/page.tsx → useFacetSection).
# El buscador manda los filtros como facets {key, values, exact}; un texto
# escrito va con exact False ("contiene"). Los pases de estas pruebas llevan un
# sufijo único por corrida para que la lista solo traiga los suyos.
FACET_NOMBRE = "nombre"
PASES_PARA_PAGINAR = 3
LIMITE_PAGINA = 2
PAGINAS_ESPERADAS = 2

# Lo que manda el botón "Cancelar pase" de view-pass-modal (update_pass).
CANCELAR_PASE = {"status_pase": "cancelado"}
ESTATUS_CANCELADO = "cancelado"

# Unitarios del estatus del pase (pases_entrada/unit). La fecha "hasta" se
# arma con estos días contra hoy; URL_PADRE es la liga al titular que
# create_access_pass le pone al pase de cada acompañante.
NOMBRE_PASE_UNIT = "Prueba unit pases_entrada"
DIAS_VIGENTE = 5
DIAS_VENCIDO = -1
AUTO_ACTIVACION_SI = "sí"
AUTO_ACTIVACION_NO = "no"
URL_PADRE = "https://app.linkaform.com/#/records/detail/000000000000000000000001"
REQUIERE_FOTO_E_IDENTIFICACION = ["fotografia", "identificacion"]
REQUIERE_IDENTIFICACION = ["identificacion"]
HABILITAR_SI = "sí"
HABILITAR_NO = "no"

# Unitarios de access_pass_set_status: a quién visita y quién autorizó el
# pase completo; SIN_REQUERIMIENTOS = la ubicación no pide foto ni
# identificación.
ANFITRION_PASE = "Anfitrión de prueba pases_entrada"
AUTORIZADO_POR = "Guardia de prueba pases_entrada"
SIN_REQUERIMIENTOS = []

# Unitarios de las validaciones de create_access_pass (guardado simulado).
# Desde web el teléfono va con lada (+52…); en auto registro, 10 dígitos sin
# lada. VISITA_A_UNIT es a quién visita el pase de auto registro.
TELEFONO_SIN_LADA = "8110000099"
TELEFONO_CON_LETRAS = "+52811ABC0099"
TELEFONO_CON_LADA = "+528110000099"
VISITA_A_UNIT = ["Usuario Actual"]
CAMPOS_REQUERIDOS = ("ubicaciones", "perfil_pase", "visita_a")
PASE_GUARDADO = {"status_code": 201, "json": {"id": "000000000000000000000041"}}

# Lo que regresa autorizar_pase_acceso: el catálogo de quién autoriza el pase.
AUTORIZACION_PASE = {"autorizado_por": AUTORIZADO_POR}

# Unitarios de update_full_pass (Editar pase de entrada): el pase que se edita
# y un vehículo y un equipo con foto, con las llaves cortas que manda el front
# (las mismas que regresa get_my_pases).
FOLIO_PASE_UNIT = "PASE-QA-1"
ID_PASE_UNIT = "0000000000000000000000a1"
FOTO_VEHICULO_PASE = [{"file_name": "auto-qa.jpg", "file_url": "https://ejemplo.com/auto-qa.jpg"}]
FOTO_EQUIPO_PASE = [{"file_name": "laptop-qa.jpg", "file_url": "https://ejemplo.com/laptop-qa.jpg"}]
VEHICULO_CON_FOTO = {
    "tipo": "Automóvil",
    "marca": "Nissan",
    "modelo": "Versa",
    "placas": "QA-123",
    "color": "Blanco",
    "estado": "Nuevo León",
    "foto_vehiculo": FOTO_VEHICULO_PASE,
}
EQUIPO_CON_FOTO = {
    "tipo": "Computo",
    "nombre": "Laptop QA",
    "marca": "Dell",
    "modelo": "Latitude",
    "serie": "SERIE-QA-1",
    "color": "Negro",
    "foto_equipo": FOTO_EQUIPO_PASE,
}
EDICION_GUARDADA = {"status_code": 202}

# Extender un pase vencido (TB-427): el pase se vence moviendo sus fechas al
# pasado, solo para simular que pasaron los días; después se edita la fecha
# "hasta" a mañana, como hace el cliente en vez de crear un pase nuevo.
DIAS_VENCIDO_DESDE = -5
DIAS_VENCIDO_HASTA = -1
DIAS_EXTENSION_HASTA = 1
ESTATUS_VENCIDO = "vencido"
ESTATUS_ACTIVO = "activo"
