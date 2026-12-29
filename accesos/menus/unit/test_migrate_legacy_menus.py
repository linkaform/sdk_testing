# coding: utf-8

"""
"Migrar" de Configuración de Menús (migrate_legacy_menus de base) en modo de
prueba (dry_run), con la forma legacy y el catálogo de menús simulados.
Notion: TB-423. Ticket 2612-1985.
"""

import pytest

from lkf_modules.base.items.scripts.Base.base_utils import Base
from account_settings import settings

from ..data.migrar_menus_data import (
    USUARIO_LEGACY_SIN_MENUS_CONOCIDOS,
    LLAVES_CATALOGO,
)


@pytest.fixture(scope="module")
def base_menus():
    return Base(settings, use_api=False)


@pytest.mark.bug(1985)
def test_migrar_un_usuario_sin_menus_conocidos_no_le_da_todo_el_catalogo(base_menus, mocker):
    """
    TB-423: si ninguno de los menús legacy del usuario está en
    PERMISSION_MODULE_MAP, no hay nada que migrar. migrate_legacy_menus le
    pide al catálogo los menús con una lista de llaves vacía, y esa búsqueda
    sin filtro regresa todo el catálogo: el usuario quedaría con todos los
    menús de la cuenta.
    """
    base = base_menus
    acc = base.Accesos
    llave = acc.menu_catalog_fields["catalog_key"]
    catalogo = [{llave: k} for k in LLAVES_CATALOGO]

    def buscar(catalog_id, mango_query):
        filtro = mango_query.get("selector") or {}
        if not filtro:
            return [dict(r) for r in catalogo]
        llaves = filtro[f"answers.{llave}"]["$in"]
        return [dict(r) for r in catalogo if r[llave] in llaves]

    mocker.patch.object(base, "get_menus_x_users", return_value=[dict(USUARIO_LEGACY_SIN_MENUS_CONOCIDOS)])
    mocker.patch.object(base, "_get_user_menu_record", return_value={})
    mocker.patch.object(acc.lkf_api, "search_catalog", side_effect=buscar)

    resultado = base.migrate_legacy_menus(user_ids=USUARIO_LEGACY_SIN_MENUS_CONOCIDOS["user_id"], dry_run=True)

    assert len(resultado) == 1, f"Resultado: {resultado}"
    assert resultado[0].get("menu_count") == 0, f"El usuario recibiría {resultado[0].get('menu_count')} menús del catálogo"
