# coding: utf-8

"""
2612-1908: los tags de una incidencia se eligen de la lista que cada cuenta
configura en Configuración Módulo Seguridad ("Tags de incidencias").
"""

import pytest

from .helpers import editar_simulado, seguimiento_simulado
from ..data.incidencias_data import FOLIO_INCIDENCIA, INCIDENCIA_CON_TAGS

pytestmark = pytest.mark.back("sanic")


def _configuracion(acc, mocker, *registros):
    cr = mocker.patch.object(acc, "cr", create=True)
    cr.aggregate.return_value = [dict(r) for r in registros]
    return cr.aggregate


def _tags(acc, guardar):
    grupo = guardar.call_args.args[0]["answers"].get(acc.incidence_fields["tags"], [])
    return [t[acc.incidence_fields["tag"]] for t in grupo]


@pytest.mark.unit
def test_tags_de_la_configuracion_sin_vacios_ni_repetidos(accesos_no_api, mocker):
    """La lista sale del registro más reciente de la configuración, sin tags vacíos ni repetidos."""
    acc = accesos_no_api
    tag = acc.conf_modulo_seguridad["tag_incidencia"]
    consulta = _configuracion(acc, mocker, {"tags_incidencias": [
        {tag: "Rutina"}, {tag: " Comisión de Seguridad e Higiene "}, {tag: ""}, {}, {tag: "Rutina"}]})

    assert acc.get_tags_incidencias() == ["Rutina", "Comisión de Seguridad e Higiene"]
    match, orden, _, proyeccion = consulta.call_args.args[0]
    assert match["$match"] == {"deleted_at": {"$exists": False}, "form_id": acc.CONF_MODULO_SEGURIDAD}
    assert orden == {"$sort": {"updated_at": -1}}
    assert acc.conf_modulo_seguridad["grupo_tags_incidencias"] in proyeccion["$project"]["tags_incidencias"]


@pytest.mark.unit
def test_sin_registro_de_configuracion_no_hay_tags(accesos_no_api, mocker):
    """Regresa una lista vacía: con eso la web oculta la sección."""
    acc = accesos_no_api
    _configuracion(acc, mocker)

    assert acc.get_tags_incidencias() == []


@pytest.mark.unit
def test_con_configuracion_sin_tags_capturados_no_hay_tags(accesos_no_api, mocker):
    """La cuenta tiene su configuración, pero nunca capturó el grupo de tags."""
    acc = accesos_no_api
    _configuracion(acc, mocker, {})

    assert acc.get_tags_incidencias() == []


@pytest.mark.unit
def test_editar_reemplaza_los_tags_por_los_que_se_mandan(accesos_no_api, mocker):
    """Los tags que se mandan reemplazan a los que había."""
    acc = accesos_no_api
    mocks = editar_simulado(acc, mocker, antes=INCIDENCIA_CON_TAGS)

    acc.update_incidence({"tags": ["Rutina"]}, FOLIO_INCIDENCIA)

    assert _tags(acc, mocks["guardar"]) == ["Rutina"]


@pytest.mark.unit
def test_editar_con_la_lista_vacia_quita_todos_los_tags(accesos_no_api, mocker):
    """Quitar todos los tags no es lo mismo que no mandarlos."""
    acc = accesos_no_api
    mocks = editar_simulado(acc, mocker, antes=INCIDENCIA_CON_TAGS)

    acc.update_incidence({"tags": []}, FOLIO_INCIDENCIA)

    assert _tags(acc, mocks["guardar"]) == []


@pytest.mark.unit
def test_quien_puede_editar_y_no_manda_los_tags_los_conserva(accesos_no_api, mocker):
    """patch_forms_answers reemplaza el registro: quien no manda los tags no debe borrar los que ya tenía."""
    acc = accesos_no_api
    mocks = editar_simulado(acc, mocker, antes={**INCIDENCIA_CON_TAGS, "puede_editar": True})

    acc.update_incidence({"estatus": "cerrado"}, FOLIO_INCIDENCIA)

    assert _tags(acc, mocks["guardar"]) == INCIDENCIA_CON_TAGS["tags"]


@pytest.mark.unit
def test_quien_no_puede_editar_y_no_manda_los_tags_los_conserva(accesos_no_api, mocker):
    """Cerrar una incidencia ajena tampoco borra sus tags."""
    acc = accesos_no_api
    mocks = editar_simulado(acc, mocker, antes={**INCIDENCIA_CON_TAGS, "puede_editar": False})

    acc.update_incidence({"estatus": "cerrado"}, FOLIO_INCIDENCIA)

    assert _tags(acc, mocks["guardar"]) == INCIDENCIA_CON_TAGS["tags"]


def _tags_tras_cerrar_sin_permiso(acc, mocker, tags, conservar_datos):
    """La web y la app mandan la incidencia completa: quien no la puede editar no quita ni cambia sus tags."""
    mocks = editar_simulado(acc, mocker, antes={**INCIDENCIA_CON_TAGS, "puede_editar": False})
    acc.update_incidence({"estatus": "cerrado", "tags": tags}, FOLIO_INCIDENCIA, conservar_datos=conservar_datos)
    return _tags(acc, mocks["guardar"])


@pytest.mark.unit
def test_sin_permiso_de_edicion_no_quita_los_tags(accesos_no_api, mocker):
    """Manda la lista vacía."""
    assert _tags_tras_cerrar_sin_permiso(accesos_no_api, mocker, [], False) == INCIDENCIA_CON_TAGS["tags"]


@pytest.mark.unit
def test_sin_permiso_de_edicion_no_cambia_los_tags(accesos_no_api, mocker):
    """Manda otro tag."""
    assert _tags_tras_cerrar_sin_permiso(accesos_no_api, mocker, ["Otro"], False) == INCIDENCIA_CON_TAGS["tags"]


@pytest.mark.unit
def test_sin_permiso_y_conservando_datos_no_quita_los_tags(accesos_no_api, mocker):
    """Manda la lista vacía con conservar_datos."""
    assert _tags_tras_cerrar_sin_permiso(accesos_no_api, mocker, [], True) == INCIDENCIA_CON_TAGS["tags"]


@pytest.mark.unit
def test_sin_permiso_y_conservando_datos_no_cambia_los_tags(accesos_no_api, mocker):
    """Manda otro tag con conservar_datos."""
    assert _tags_tras_cerrar_sin_permiso(accesos_no_api, mocker, ["Otro"], True) == INCIDENCIA_CON_TAGS["tags"]


@pytest.mark.unit
def test_agregar_seguimiento_conserva_los_tags(accesos_no_api, mocker):
    """Un seguimiento guarda el registro completo: no debe borrar los tags de la incidencia."""
    acc = accesos_no_api
    guardar = seguimiento_simulado(acc, mocker, [dict(INCIDENCIA_CON_TAGS)])

    acc.update_incidence_seguimiento(FOLIO_INCIDENCIA, {"accion_correctiva_incidencia": "Se revisó",
                                                        "fecha_inicio_seg": "2026-12-08 10:00:00"}, None)

    assert _tags(acc, guardar) == INCIDENCIA_CON_TAGS["tags"]
