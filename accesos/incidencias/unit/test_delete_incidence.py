# coding: utf-8

"""
Eliminar incidencias desde la tabla (delete_incidence en Sanic) con el
permiso y el borrado simulados.
Notion: TB-398.
"""

import pytest

from ..data.incidencias_data import FOLIOS_A_ELIMINAR

pytestmark = pytest.mark.back("sanic")


@pytest.mark.unit
@pytest.mark.target("delete_incidence")
def test_eliminar_incidencias_sin_permiso_no_borra_nada(accesos_no_api, mocker):
    """
    TB-398: un usuario sin permiso de borrar en la bitácora de incidencias
    debe recibir un error y no se debe mandar a borrar ninguna incidencia.
    Si no, cualquiera borra evidencia de lo que pasó en la caseta.
    """
    acc = accesos_no_api
    mocker.patch.object(acc, "can_delete_records", return_value=False)
    mocker.patch.object(acc, "get_record_by_folio", return_value={"_id": "6a0000000000000000000001"})
    borrar = mocker.patch.object(acc.lkf_api, "patch_record_list", return_value={"status_code": 202})

    with pytest.raises(Exception, match="permiso para eliminar incidencias"):
        acc.delete_incidence(list(FOLIOS_A_ELIMINAR))

    assert not borrar.called, "Se mandaron a borrar incidencias sin permiso"
