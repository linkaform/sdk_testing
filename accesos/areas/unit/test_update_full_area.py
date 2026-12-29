# coding: utf-8

"""
Editar un área desde su modal (update_full_area en Sanic) con el catálogo de
contacto y el guardado simulados.
Notion: TB-390. Ticket 2612-1984.
"""

import pytest

from ..data.areas_data import (
    AREA_RECORD_ID,
    GUARDADO_OK,
    EDICION_DIRECCION_INEXISTENTE,
)

pytestmark = pytest.mark.back("sanic")


@pytest.mark.bug(1984)
def test_editar_un_area_con_una_direccion_que_no_existe_no_borra_el_contacto(accesos_no_api, mocker):
    """
    TB-390: si la dirección elegida ya no está en el catálogo de contacto,
    get_area_contact_details regresa {}. update_full_area no debe mandar ese
    contacto vacío: el área se quedaría sin dirección.
    """
    acc = accesos_no_api
    mocker.patch.object(acc, "get_area_contact_details", return_value={})
    guardar = mocker.patch.object(acc.lkf_api, "patch_multi_record", return_value=dict(GUARDADO_OK))

    acc.update_full_area(AREA_RECORD_ID, dict(EDICION_DIRECCION_INEXISTENTE))

    answers = guardar.call_args.kwargs["answers"]
    assert answers[acc.mf["nombre_area"]] == EDICION_DIRECCION_INEXISTENTE["nombre"]
    assert acc.CONTACTO_CAT_OBJ_ID not in answers, "Se mandó el contacto vacío y el área pierde su dirección"
