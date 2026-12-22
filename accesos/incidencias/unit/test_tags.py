# coding: utf-8

"""
2612-1908: los tags de una incidencia se eligen de la lista que cada cuenta
configura en Configuración Módulo Seguridad ("Tags de incidencias").
"""

import pytest

from .helpers import editar_simulado
from ..data.incidencias_data import FOLIO_INCIDENCIA

pytestmark = pytest.mark.back("sanic")


def _configuracion(acc, mocker, *registros):
    cr = mocker.patch.object(acc, "cr", create=True)
    cr.aggregate.return_value = [dict(r) for r in registros]
    return cr.aggregate


@pytest.mark.bug(1908)
def test_tags_de_la_configuracion_sin_vacios_ni_repetidos(accesos_no_api, mocker):
    acc = accesos_no_api
    tag = acc.conf_modulo_seguridad["tag_incidencia"]
    consulta = _configuracion(acc, mocker, {"tags_incidencias": [
        {tag: "Rutina"}, {tag: " Comisión de Seguridad e Higiene "}, {tag: ""}, {}, {tag: "Rutina"}]})

    assert acc.get_tags_incidencias() == ["Rutina", "Comisión de Seguridad e Higiene"]
    match, orden, _, proyeccion = consulta.call_args.args[0]
    assert match["$match"] == {"deleted_at": {"$exists": False}, "form_id": acc.CONF_MODULO_SEGURIDAD}
    assert orden == {"$sort": {"updated_at": -1}}
    assert acc.conf_modulo_seguridad["grupo_tags_incidencias"] in proyeccion["$project"]["tags_incidencias"]


@pytest.mark.bug(1908)
@pytest.mark.parametrize("registros", [[], [{}], [{"tags_incidencias": None}]])
def test_cuenta_sin_tags_configurados(accesos_no_api, mocker, registros):
    acc = accesos_no_api
    _configuracion(acc, mocker, *registros)

    assert acc.get_tags_incidencias() == []


@pytest.mark.bug(1908)
@pytest.mark.parametrize("tags", [["Rutina"], []])
def test_editar_guarda_los_tags_y_quitarlos_todos_vacia_el_grupo(accesos_no_api, mocker, tags):
    # patch_forms_answers reemplaza el registro: sin tags el grupo no se manda.
    acc = accesos_no_api
    mocks = editar_simulado(acc, mocker)

    acc.update_incidence({"tags": tags}, FOLIO_INCIDENCIA)

    grupo = mocks["guardar"].call_args.args[0]["answers"].get(acc.incidence_fields["tags"], [])
    assert [t[acc.incidence_fields["tag"]] for t in grupo] == tags
