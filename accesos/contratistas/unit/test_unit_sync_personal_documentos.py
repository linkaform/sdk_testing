# coding: utf-8

"""Contratistas: al ligar o desligar gente y activos de un contrato, solo se
mandan al cliente los documentos que le faltan.

Antes se reenviaban todos y la fila de la sync quedaba ocupada minutos en cada
cambio. Se corren a mano (no están en test_unit_cases.py).
"""

import pytest
from bson import ObjectId

pytestmark = pytest.mark.back("sanic")

CLI, CTR, REL, CONTRATO = "cli1", "ctr1", "rel1", "c1"
D1 = "6900000000000000000000a1"
D2 = "6900000000000000000000a2"


def documento(acc, rid, versiones=1, empresa=CTR):
    f = acc.ctr_f["documentos_de_cumplimiento"]
    return {"_id": ObjectId(rid), "answers": {
        f["dueno_empresa_id"]: empresa, f["dueno_empleado_id"]: "emp1",
        f["compartido_con"]: [{f["compartido_con_id"]: CLI}],
        f["versiones"]: [{f["version_numero"]: n + 1} for n in range(versiones)]}}


@pytest.fixture
def cuenta(accesos_no_api, mocker):
    """El contratista con un contrato del cliente, el empleado emp1 y dos documentos suyos."""
    acc = accesos_no_api
    acc.DOCUMENTOS_FORM, acc.CONTRATOS_FORM = 1, 3
    fc = acc.ctr_f["contratos_de_servicio"]
    acc.con = {"_id": "con1", "answers": {}}
    acc.docs = [documento(acc, D1), documento(acc, D2, versiones=2)]
    contrato = {"_id": CONTRATO, "answers": {
        fc["relacion_id"]: REL, fc["cliente_id"]: CLI, fc["contratista_id"]: CTR,
        fc["empleados"]: [{fc["empleado_id"]: "emp1"}], fc["activos"]: [{fc["activo_id"]: "act1"}]}}
    mocker.patch.object(acc, "_ctr_get", side_effect=lambda form, rid: contrato if rid == CONTRATO else {
        "_id": rid, "answers": {acc.Employee.employee_fields["worker_name"]: "Ana"}})
    mocker.patch.object(acc, "_ctr_find", side_effect=lambda form, match=None, **k: acc.docs)
    mocker.patch.object(acc, "sync_conexion", return_value=acc.con)
    mocker.patch.object(acc, "sync_yo", return_value=acc)
    mocker.patch.object(acc, "sync_compartir_relacion", return_value=[])  # test_unit_equivalencias.py
    mocker.patch.object(acc, "_eqv_answers_para", return_value=lambda a: a or {})
    mocker.patch.object(acc, "sync_documento").__name__ = "sync_documento"  # sale en el log si falla
    return acc


def mandados(acc, mocker, respuesta):
    """
    Corre sync_personal_a_cliente con lo que contesta el cliente y regresa los
    documentos que se mandaron. Si manda de menos, al cliente le falta un
    documento del empleado; si manda de más, los cambios siguientes esperan
    minutos en la fila.
    """
    mocker.patch.object(acc, "sync_llamar", return_value=respuesta)
    acc.sync_personal_a_cliente(CONTRATO)
    # Solo a esta conexión: a los otros clientes no les cambió nada.
    assert all(x.kwargs == {"solo": acc.con} for x in acc.sync_documento.call_args_list)
    return [x.args[0] for x in acc.sync_documento.call_args_list]


@pytest.mark.unit
@pytest.mark.target("sync_personal_a_cliente")
def test_si_ya_tiene_todos_no_se_manda_ninguno(cuenta, mocker):
    """El caso de cada día: el cliente ya tiene los documentos."""
    assert mandados(cuenta, mocker, {"documentos": {D1: 1, D2: 2}}) == []


@pytest.mark.unit
@pytest.mark.target("sync_personal_a_cliente")
def test_se_manda_el_que_no_tiene(cuenta, mocker):
    """Se subió antes de ligar al empleado: no pudo llegar entonces."""
    assert mandados(cuenta, mocker, {"documentos": {D2: 2}}) == [D1]


@pytest.mark.unit
@pytest.mark.target("sync_personal_a_cliente")
def test_se_manda_el_que_tiene_menos_versiones(cuenta, mocker):
    """Al cliente se le quedó la versión anterior."""
    assert mandados(cuenta, mocker, {"documentos": {D1: 1, D2: 1}}) == [D2]


@pytest.mark.unit
@pytest.mark.target("sync_personal_a_cliente")
def test_no_se_pisa_el_que_tiene_mas_versiones(cuenta, mocker):
    """El cliente tiene uno más nuevo que el de aquí."""
    assert mandados(cuenta, mocker, {"documentos": {D1: 1, D2: 3}}) == []


@pytest.mark.unit
@pytest.mark.target("sync_personal_a_cliente")
def test_si_uno_falla_se_mandan_los_demas(cuenta, mocker):
    """Un documento que el cliente rechaza no detiene a los otros."""
    cuenta.sync_documento.side_effect = [Exception("rechazado"), []]
    assert mandados(cuenta, mocker, {"documentos": {}}) == [D1, D2]


@pytest.mark.unit
@pytest.mark.target("sync_personal_a_cliente")
def test_no_se_insiste_con_el_que_borro_el_cliente(cuenta, mocker):
    """El cliente lo rechazaría de todos modos."""
    assert mandados(cuenta, mocker, {"documentos": {D1: "borrado", D2: 2}}) == []


@pytest.mark.unit
@pytest.mark.target("sync_personal_a_cliente")
def test_si_el_cliente_no_dice_que_tiene_van_todos(cuenta, mocker):
    """Su servicio tiene una versión anterior: se queda como antes."""
    assert mandados(cuenta, mocker, {"contrato": CONTRATO}) == [D1, D2]


@pytest.mark.unit
@pytest.mark.target("sync_personal_a_cliente")
def test_solo_pregunta_por_los_suyos_compartidos_con_ese_cliente(cuenta, mocker):
    """Con una sola conexión ya no pasa por el filtro de sync_documento: un
    documento de otra empresa le llegaría al cliente como si fuera mío."""
    mandados(cuenta, mocker, {"documentos": {D1: 1, D2: 2}})
    f = cuenta.ctr_f["documentos_de_cumplimiento"]
    match = cuenta._ctr_find.call_args.args[1]
    assert match[f"answers.{f['dueno_empresa_id']}"] == CTR
    assert match[f"answers.{f['compartido_con']}.{f['compartido_con_id']}"] == CLI
    # Los de su gente y los de sus activos en este contrato, no los de otros.
    assert match["$or"] == [{f"answers.{f['dueno_empleado_id']}": {"$in": ["emp1"]}},
                            {f"answers.{f['dueno_equipo_id']}": {"$in": ["act1"]}}]
    assert cuenta.sync_llamar.call_args.args[2]["documentos"] == [D1, D2]


@pytest.mark.unit
@pytest.mark.target("sync_personal_a_cliente")
def test_contrato_con_activos_y_sin_gente(cuenta, mocker):
    """Los documentos de los activos también van cuando aún no hay empleados."""
    cuenta._ctr_get(3, CONTRATO)["answers"][cuenta.ctr_f["contratos_de_servicio"]["empleados"]] = []
    assert mandados(cuenta, mocker, {"documentos": {D1: 1}}) == [D2]


@pytest.mark.unit
@pytest.mark.target("_sync_documentos_que_tengo")
def test_el_cliente_contesta_solo_por_los_de_ese_contratista(cuenta, mocker):
    """De los borrados lo dice, de los de otra empresa no; un id inválido no truena."""
    otro, borrado = "6900000000000000000000a3", "6900000000000000000000a4"
    filas = [documento(cuenta, D2, versiones=2), documento(cuenta, otro, empresa="ctr2"),
             {"_id": ObjectId(borrado), "deleted_at": "2026-12-20"}]
    mocker.patch.object(cuenta, "cr", mocker.Mock(**{"find.return_value": filas}))
    out = cuenta._sync_documentos_que_tengo(cuenta, CTR, [D1, D2, otro, borrado, "no-es-id"])
    assert out == {D2: 2, borrado: "borrado"}
    consulta = cuenta.cr.find.call_args.args[0]
    assert consulta["form_id"] == cuenta.DOCUMENTOS_FORM and len(consulta["_id"]["$in"]) == 4


@pytest.mark.unit
@pytest.mark.target("_sync_in_personal")
def test_el_cliente_contesta_al_recibir_el_personal(cuenta, mocker):
    """Contesta solo si le preguntan: un contratista con versión anterior no lo hace."""
    fr = cuenta.ctr_f["relaciones_entre_empresas"]
    contrato = cuenta._ctr_get(3, CONTRATO)
    contrato["answers"][cuenta.ctr_f["contratos_de_servicio"]["empleados"]] = []
    mocker.patch.object(cuenta, "_ctr_get", side_effect=lambda form, rid: contrato if rid == CONTRATO else {
        "_id": REL, "answers": {fr["contratista_id"]: CTR, fr["contratista"]: "Contratista"}})
    mocker.patch.object(cuenta, "sync_yo_remoto")
    mocker.patch.object(cuenta, "cr", mocker.Mock(**{"find.return_value": [documento(cuenta, D1)]}))
    pide = {"contrato_id": CONTRATO, "empleados": [], "personas": []}
    assert "documentos" not in cuenta._sync_in_personal(cuenta, REL, pide)
    assert cuenta._sync_in_personal(cuenta, REL, {**pide, "documentos": [D1, D2]})["documentos"] == {D1: 1}


@pytest.mark.unit
@pytest.mark.target("sync_personal_a_cliente")
def test_si_el_cliente_acepta_lotes_van_juntos(cuenta, mocker):
    """Uno por uno tardaba de 20 a 35 segundos cada documento."""
    lote = mocker.patch.object(cuenta, "_sync_documentos_en_lote")
    assert mandados(cuenta, mocker, {"documentos": {}, "lote": True}) == []
    lote.assert_called_once_with(cuenta.con, [D1, D2])


@pytest.mark.unit
@pytest.mark.target("sync_personal_a_cliente")
def test_no_se_insiste_con_documentos_de_un_activo_que_ya_no_piden(cuenta, mocker):
    """El cliente quitó ese tipo de activo: rechazaba sus documentos en cada cambio."""
    f = cuenta.ctr_f["documentos_de_cumplimiento"]
    cuenta.docs[0]["answers"][f["dueno_equipo_id"]] = "act1"
    assert mandados(cuenta, mocker, {"documentos": {}, "activos": []}) == [D2]
    cuenta.sync_documento.reset_mock()
    assert mandados(cuenta, mocker, {"documentos": {}, "activos": ["act1"]}) == [D1, D2]
