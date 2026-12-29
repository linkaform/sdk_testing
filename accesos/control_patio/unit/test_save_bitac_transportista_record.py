# coding: utf-8

"""
Guardar el detalle de un camión de Control de patio
(save_bitac_transportista_record en Sanic) con el guardado simulado.
Notion: TB-422.
"""

import pytest

from ..data.control_patio_data import (
    REGISTRO_CAMION,
    GUARDADO_PATIO_OK,
    CONDUCTOR_ANALIZADO,
)

pytestmark = pytest.mark.back("sanic")


@pytest.mark.unit
@pytest.mark.target("save_bitac_transportista_record")
def test_analizar_con_ia_guarda_el_nombre_y_la_licencia_del_conductor(accesos_no_api, mocker):
    """
    TB-422: "Analizar con IA" del detalle manda el nombre y la licencia del
    conductor en la llave conductor. save_bitac_transportista_record debe
    guardarlos en la bitácora; si no lee esa llave, el detalle avisa que
    llenó los campos pero no se guarda nada.
    """
    acc = accesos_no_api
    f = acc.bitacora_transportista_fields
    guardar = mocker.patch.object(acc.lkf_api, "patch_multi_record", return_value=dict(GUARDADO_PATIO_OK))

    acc.save_bitac_transportista_record(REGISTRO_CAMION, dict(CONDUCTOR_ANALIZADO))

    assert guardar.called, "No se mandó a guardar nada del conductor"
    answers = guardar.call_args.kwargs["answers"]
    conductor = CONDUCTOR_ANALIZADO["conductor"]
    assert answers.get(f["conductor"]) == conductor["nombre"]
    assert answers.get(f["num_licencia"]) == conductor["no_licencia"]
