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
    CAMPOS_SOLO_LINKAFORM,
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


def _revisar_que_conserva_el_robo(acc, mocker, puede_editar):
    """
    El patch reemplaza el registro completo: los datos del robo que no vienen
    se toman de la versión de antes, también cuando el usuario no es quien la creó.
    """
    antes = {**INCIDENCIA_AJENA, "puede_editar": puede_editar}
    guardar = editar_simulado(acc, mocker, antes=antes)["guardar"]

    acc.update_incidence({"estatus": "cerrado"}, FOLIO_INCIDENCIA)

    f = acc.incidence_fields
    answers = guardar.call_args.args[0]["answers"]
    assert answers[f["placas"]] == antes["placas"]
    assert answers[f["marca"]] == antes["marca"]


@pytest.mark.unit
def test_quien_puede_editar_y_no_manda_los_datos_del_robo_los_conserva(accesos_no_api, mocker):
    """El usuario sí puede editar la incidencia."""
    _revisar_que_conserva_el_robo(accesos_no_api, mocker, puede_editar=True)


@pytest.mark.unit
def test_quien_no_puede_editar_y_no_manda_los_datos_del_robo_los_conserva(accesos_no_api, mocker):
    """El usuario no es quien la creó."""
    _revisar_que_conserva_el_robo(accesos_no_api, mocker, puede_editar=False)


@pytest.mark.unit
def test_editar_guarda_las_placas_que_se_mandan(accesos_no_api, mocker):
    """Lo que manda quien edita gana sobre lo que había."""
    acc = accesos_no_api
    guardar = editar_simulado(acc, mocker, antes=incidencia_con_falla(acc))["guardar"]

    acc.update_incidence({"placas": PLACAS_CORREGIDAS}, FOLIO_INCIDENCIA)

    answers = guardar.call_args.args[0]["answers"]
    assert answers[acc.incidence_fields["placas"]] == PLACAS_CORREGIDAS


@pytest.mark.unit
def test_editar_con_las_placas_vacias_las_borra(accesos_no_api, mocker):
    """Dejarlas vacías también gana sobre lo que había."""
    acc = accesos_no_api
    guardar = editar_simulado(acc, mocker, antes=incidencia_con_falla(acc))["guardar"]

    acc.update_incidence({"placas": ""}, FOLIO_INCIDENCIA)

    answers = guardar.call_args.args[0]["answers"]
    assert answers[acc.incidence_fields["placas"]] == ""


@pytest.mark.unit
def test_editar_conserva_el_color_de_piel_con_el_valor_de_la_forma(accesos_no_api, mocker):
    """La lista regresa el color de piel como texto legible; al conservarlo se guarda como la opción de la forma."""
    acc = accesos_no_api
    guardar = editar_simulado(acc, mocker, antes={**INCIDENCIA_AJENA, "puede_editar": True, "color_piel": "Muy clara"})["guardar"]

    acc.update_incidence({"estatus": "abierto"}, FOLIO_INCIDENCIA)

    answers = guardar.call_args.args[0]["answers"]
    assert answers[acc.incidence_fields["color_piel"]] == "muy_clara"


@pytest.mark.unit
def test_editar_conserva_los_campos_que_solo_se_capturan_en_linkaform(accesos_no_api, mocker):
    """El patch reemplaza el registro completo: lo que el back no conoce se vuelve a mandar como estaba."""
    acc = accesos_no_api
    guardar = editar_simulado(acc, mocker, guardadas=CAMPOS_SOLO_LINKAFORM)["guardar"]

    acc.update_incidence({"estatus": "cerrado"}, FOLIO_INCIDENCIA)

    answers = guardar.call_args.args[0]["answers"]
    assert {k: answers.get(k) for k in CAMPOS_SOLO_LINKAFORM} == CAMPOS_SOLO_LINKAFORM
    assert answers[acc.incidence_fields["estatus"]] == "cerrado"


@pytest.mark.unit
def test_editar_puede_vaciar_los_campos_que_el_back_si_conoce(accesos_no_api, mocker):
    """Quitar todos los tags y al asignado los borra: no se reponen con lo guardado."""
    acc = accesos_no_api
    f = acc.incidence_fields
    guardadas = {f["tags"]: [{f["tag"]: "Rutina"}], f["asignado_a_catalog"]: {"x": "y"}, f["placas"]: "VIEJA"}
    guardar = editar_simulado(acc, mocker, guardadas=guardadas)["guardar"]

    acc.update_incidence({"tags": [], "asignado_a_id": None, "placas": ""}, FOLIO_INCIDENCIA)

    answers = guardar.call_args.args[0]["answers"]
    assert f["tags"] not in answers
    assert f["asignado_a_catalog"] not in answers
    assert answers[f["placas"]] == ""


@pytest.mark.unit
def test_editar_rechaza_un_folio_que_no_es_texto(accesos_no_api, mocker):
    """Un dict sería un operador de Mongo: podría tocar una incidencia que el usuario no ve."""
    acc = accesos_no_api
    guardar = editar_simulado(acc, mocker)["guardar"]

    res = acc.update_incidence({"estatus": "cerrado"}, {"$ne": None})

    assert res["status_code"] == 400
    guardar.assert_not_called()


@pytest.mark.unit
def test_editar_rechaza_un_folio_vacio(accesos_no_api, mocker):
    """Sin folio no se sabe qué incidencia editar."""
    acc = accesos_no_api
    guardar = editar_simulado(acc, mocker)["guardar"]

    res = acc.update_incidence({"estatus": "cerrado"}, "")

    assert res["status_code"] == 400
    guardar.assert_not_called()
