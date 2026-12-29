# coding: utf-8

"""
Tipo de incidencia escrito a mano en + Nuevo Incidente
(agregar_tipo_al_catalogo en Sanic) con el catálogo simulado.
Notion: TB-400.
"""

import pytest

from ..data.incidencias_data import (
    TIPO_EN_CATALOGO,
    TIPO_ESCRITO_A_MANO,
)

pytestmark = pytest.mark.back("sanic")


@pytest.mark.unit
@pytest.mark.target("agregar_tipo_al_catalogo")
def test_un_tipo_escrito_a_mano_que_ya_existe_no_se_vuelve_a_agregar(accesos_no_api, mocker):
    """
    TB-400: si el guardia escribe a mano un tipo que ya está en el catálogo
    con otros espacios, mayúsculas o acentos, no se debe volver a publicar.
    Si no, el selector de tipos se llena de duplicados.
    """
    acc = accesos_no_api
    mocker.patch.object(acc, "catalogo_incidencias_plano", return_value=[{"incidente": TIPO_EN_CATALOGO, "categoria": "", "sub_categoria": ""}])
    publicar = mocker.patch.object(acc.lkf_api, "post_catalog_answers", return_value={"status_code": 201})

    res = acc.agregar_tipo_al_catalogo(TIPO_ESCRITO_A_MANO)

    assert res is None
    assert not publicar.called, f"Se publicó otra vez '{TIPO_ESCRITO_A_MANO}' en el catálogo"
