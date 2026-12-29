# coding: utf-8

"""Contratistas: datos que el back agrega a los listados para los filtros del
diseño Flujo industrial (2026-12-19). Back: contratistas_sesiones.py,
contratistas_contratos.py y contratistas_empresa.py.

- Sesiones del empleado: `list_sesiones(empleado_id=...)` filtra en Mongo, no
  después del tope de 500.
- Contratos: cada contrato trae `relacion_estatus` (filtro "Actividad del
  contratista") con una sola consulta a relaciones.
- REPSE: `repse_out` regresa el folio de ingreso aparte del aviso de registro.

Se corren a mano (no están en test_unit_cases.py).
"""

import pytest

pytestmark = pytest.mark.back("sanic")

EMPLEADO_ID = "6900000000000000000000e9"
REL_ACTIVA = "6900000000000000000000a1"
REL_INACTIVA = "6900000000000000000000a2"
SESIONES_FORM, RELACIONES_FORM = 9101, 9102


@pytest.mark.unit
@pytest.mark.target("list_sesiones")
def test_sesiones_del_empleado_se_filtran_en_la_consulta(accesos_no_api, mocker):
    """
    Con empleado_id la consulta a Mongo pide solo las sesiones donde está
    inscrito. Si el filtro se hiciera después, una cuenta con más de 500
    sesiones dejaría fuera las del empleado sin avisar.
    """
    acc = accesos_no_api
    f = acc.ctr_f["sesiones_de_capacitacion"]
    mocker.patch.object(acc, "SESIONES_FORM", SESIONES_FORM, create=True)
    find = mocker.patch.object(acc, "_ctr_find", return_value=[])

    acc.list_sesiones(empleado_id=EMPLEADO_ID)
    match = find.call_args.args[1]
    assert match[f"answers.{f['participantes']}.{f['participante_id']}"] == EMPLEADO_ID

    acc.list_sesiones()
    assert not any(f["participantes"] in k for k in find.call_args.args[1])


@pytest.mark.unit
@pytest.mark.target("_ctr_estatus_relaciones")
def test_estatus_de_relaciones_en_una_sola_consulta(accesos_no_api, mocker):
    """
    El filtro "Actividad del contratista" usa el estatus de la relación de
    cada contrato. Se pide en una consulta con $in (no una por fila); ids
    vacíos o inválidos se ignoran y una relación sin estatus cuenta como Activo.
    """
    from lkf_addons.accesos.contratistas_contratos import opt

    acc = accesos_no_api
    fr = acc.ctr_f["relaciones_entre_empresas"]
    mocker.patch.object(acc, "RELACIONES_FORM", RELACIONES_FORM, create=True)
    find = mocker.patch.object(acc, "_ctr_find", return_value=[
        {"_id": REL_ACTIVA, "answers": {}},
        {"_id": REL_INACTIVA, "answers": {fr["estatus"]: opt("Inactivo")}},
    ])

    out = acc._ctr_estatus_relaciones([REL_ACTIVA, REL_INACTIVA, REL_ACTIVA, "", "no-es-id"])
    assert out == {REL_ACTIVA: "Activo", REL_INACTIVA: "Inactivo"}
    assert find.call_count == 1
    assert len(find.call_args.args[1]["_id"]["$in"]) == 2

    find.reset_mock()
    assert acc._ctr_estatus_relaciones(["", None]) == {}
    find.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("_reg_repse", "repse_out")
def test_repse_guarda_y_regresa_el_folio_de_ingreso(accesos_no_api, mocker):
    """
    El folio de ingreso es un dato aparte del aviso de registro (folio): se
    guarda si viene y se regresa vacío si la empresa no lo tiene.
    """
    from datetime import date

    from lkf_addons.accesos.contratistas_empresa import repse_out

    acc = accesos_no_api
    f = acc.ctr_f["empresas"]
    mocker.patch.object(acc, "_ctr_hoy", return_value=date(2026, 6, 15))

    guardado, _ = acc._reg_repse({"folio": "AR4935/2026", "folio_ingreso": " 67430 ", "fin": "2027-01-01"})
    assert guardado[f["repse_ingreso"]] == "67430"
    assert guardado[f["repse_folio"]] == "AR4935/2026"
    sin_ingreso, _ = acc._reg_repse({"folio": "AR4935/2026", "fin": "2027-01-01"})
    assert f["repse_ingreso"] not in sin_ingreso

    assert repse_out(f, guardado, date(2026, 6, 15))["folio_ingreso"] == "67430"
    assert repse_out(f, {}, date(2026, 6, 15))["folio_ingreso"] == ""
