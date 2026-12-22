# coding: utf-8

"""
Editar una incidencia (update_incidence en Sanic: modal de edición y detalle)
sin tocar la cuenta: se simulan la incidencia de antes y el guardado, y se
revisa qué se manda a guardar.
Notion: TB-346 y TB-348.
"""

import pytest

from .helpers import editar_simulado, incidencia_con_falla
from ..data.incidencias_data import (
    FOLIO_INCIDENCIA,
    EDICION_CATALOGO,
    EDICION_SIN_LIGA,
    INCIDENCIA_AJENA,
    PLACAS_CORREGIDAS,
)

pytestmark = pytest.mark.back("sanic")


@pytest.mark.bug(1601)
def test_editar_no_guarda_categoria_tipo_ni_subcategoria_fuera_del_catalogo(accesos_no_api, mocker):
    """
    TB-346: al editar, la categoría, el tipo y la subcategoría van en el
    catálogo de incidencias. Antes update_incidence de Sanic además los
    escribía como respuestas sueltas.
    Ticket 2611-1601.
    """
    acc = accesos_no_api
    guardar = editar_simulado(acc, mocker, antes=incidencia_con_falla(acc))["guardar"]

    acc.update_incidence(dict(EDICION_CATALOGO), FOLIO_INCIDENCIA)

    f = acc.incidence_fields
    answers = guardar.call_args.args[0]["answers"]
    sueltos = [campo for campo in ("categoria", "incidencia", "sub_categoria") if f[campo] in answers]
    assert not sueltos, f"Se guardaron fuera del catálogo: {sueltos}"


@pytest.mark.bug(1602)
def test_editar_conserva_la_liga_a_la_falla_generada(accesos_no_api, mocker):
    """
    TB-348: editar una incidencia que se reportó como falla no manda la liga
    (el front no la tiene en el formulario); el back debe conservarla de la
    versión de antes para que la incidencia siga ligada a su falla.
    Ticket 2611-1602.
    """
    acc = accesos_no_api
    guardar = editar_simulado(acc, mocker, antes=incidencia_con_falla(acc))["guardar"]

    acc.update_incidence(dict(EDICION_SIN_LIGA), FOLIO_INCIDENCIA)

    answers = guardar.call_args.args[0]["answers"]
    assert acc.incidence_fields["falla_generada_url"] in answers, "Editar borra la liga a la falla"


@pytest.mark.unit
@pytest.mark.parametrize("puede_editar", [True, False])
def test_editar_sin_mandar_los_datos_del_robo_los_conserva(accesos_no_api, mocker, puede_editar):
    """
    El patch reemplaza el registro completo: los datos del robo que no vienen
    se toman de la versión de antes, también cuando el usuario no es quien la creó.
    """
    acc = accesos_no_api
    antes = {**INCIDENCIA_AJENA, "puede_editar": puede_editar}
    guardar = editar_simulado(acc, mocker, antes=antes)["guardar"]

    acc.update_incidence({"estatus": "cerrado"}, FOLIO_INCIDENCIA)

    f = acc.incidence_fields
    answers = guardar.call_args.args[0]["answers"]
    assert answers[f["placas"]] == antes["placas"]
    assert answers[f["marca"]] == antes["marca"]


@pytest.mark.unit
@pytest.mark.parametrize("placas", [PLACAS_CORREGIDAS, ""])
def test_editar_guarda_los_datos_del_robo_que_si_se_mandan(accesos_no_api, mocker, placas):
    """Lo que manda quien edita gana sobre lo que había, también si lo deja vacío."""
    acc = accesos_no_api
    guardar = editar_simulado(acc, mocker, antes=incidencia_con_falla(acc))["guardar"]

    acc.update_incidence({"placas": placas}, FOLIO_INCIDENCIA)

    answers = guardar.call_args.args[0]["answers"]
    assert answers[acc.incidence_fields["placas"]] == placas


@pytest.mark.unit
def test_editar_conserva_el_color_de_piel_con_el_valor_de_la_forma(accesos_no_api, mocker):
    """La lista regresa el color de piel como texto legible; al conservarlo se guarda como la opción de la forma."""
    acc = accesos_no_api
    guardar = editar_simulado(acc, mocker, antes={**INCIDENCIA_AJENA, "puede_editar": True, "color_piel": "Muy clara"})["guardar"]

    acc.update_incidence({"estatus": "abierto"}, FOLIO_INCIDENCIA)

    answers = guardar.call_args.args[0]["answers"]
    assert answers[acc.incidence_fields["color_piel"]] == "muy_clara"
