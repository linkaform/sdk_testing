# coding: utf-8

"""
+ Nueva Área (create_new_area en Sanic) con el catálogo de contacto y el
guardado simulados: se revisa qué respuestas se mandan a crear.
Notion: TB-388 y TB-389.
"""

import pytest

from ..data.areas_data import (
    LOCATION,
    AREA_NUEVA,
    GUARDADO_OK,
    CALLE_UBICACION,
    AREA_NUEVA_CON_USOS,
    GEOLOCALIZACION_AREA,
)

pytestmark = pytest.mark.back("sanic")


@pytest.mark.unit
@pytest.mark.target("create_new_area")
def test_un_area_nueva_sin_direccion_toma_el_contacto_de_la_ubicacion(accesos_no_api, mocker):
    """
    TB-388: si el modal no manda dirección, el área toma el contacto que se
    llama como su ubicación y lo guarda en el registro.
    """
    acc = accesos_no_api
    nombre, calle = acc.f["nombre_direccion"], acc.f["direccion_area"]
    mocker.patch.object(acc, "exists_area", return_value=False)
    buscar = mocker.patch.object(
        acc.lkf_api, "search_catalog",
        return_value=[{"_id": "c1", nombre: LOCATION, calle: CALLE_UBICACION}],
    )
    crear = mocker.patch.object(acc, "create_register", return_value=dict(GUARDADO_OK))

    acc.create_new_area(dict(AREA_NUEVA))

    selector = buscar.call_args.args[1]["selector"]
    assert selector == {f"answers.{nombre}": LOCATION}
    answers = crear.call_args.kwargs["answers"]
    assert answers[acc.CONTACTO_CAT_OBJ_ID] == {nombre: LOCATION, calle: CALLE_UBICACION}


@pytest.mark.unit
@pytest.mark.target("create_new_area")
def test_un_area_nueva_guarda_usos_y_multiple_ubicacion(accesos_no_api, mocker):
    """
    TB-389: con el payload del modal (Utilizar Área en: rondines y Múltiple
    ubicación: sí) el registro guarda los dos campos y la geolocalización.
    """
    acc = accesos_no_api
    mocker.patch.object(acc, "exists_area", return_value=False)
    mocker.patch.object(acc, "get_area_contact_details", return_value={})
    crear = mocker.patch.object(acc, "create_register", return_value=dict(GUARDADO_OK))

    acc.create_new_area(dict(AREA_NUEVA_CON_USOS), geolocation_area=dict(GEOLOCALIZACION_AREA))

    answers = crear.call_args.kwargs["answers"]
    assert answers[acc.f["multiple_ubicacion"]] == "si"
    assert answers[acc.Location.f["utilizar_area_en"]] == AREA_NUEVA_CON_USOS["usos"]
    assert answers[acc.f["geolocalizacion_area_ubicacion"]] == GEOLOCALIZACION_AREA
    assert crear.call_args.kwargs["geolocation_area"] == GEOLOCALIZACION_AREA
