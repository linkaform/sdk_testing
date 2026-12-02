# coding: utf-8

"""
Datos de los tests de "Migrar" en Configuración de Menús
(migrate_legacy_menus de base, script migrate_legacy_menus.py).
"""

# Usuario con permisos en la forma legacy cuyos menús no están en
# PERMISSION_MODULE_MAP: no tiene nada que migrar.
USUARIO_LEGACY_SIN_MENUS_CONOCIDOS = {"username": "legacy.qa", "user_id": [99423], "menus": ["menu_legacy_qa"]}

# Llaves de los elementos del catálogo ELEMENTOS MENU que regresa la búsqueda.
LLAVES_CATALOGO = ["accesos_entradas", "accesos_salidas", "notas_lista"]
