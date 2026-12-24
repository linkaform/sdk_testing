# coding: utf-8

"""Contratistas: documentos y decisiones que llegan de la otra cuenta (sync).

Back: contratistas_sync.py (_sync_in_documento, _sync_in_decision_documento). La
otra cuenta puede mandar cualquier cosa: aquí se cuida qué se le cree. Se corren a
mano (no están en test_unit_cases.py).
"""

from types import SimpleNamespace

import pytest

from ..data.contratistas_data import CLIENTE, CONTRATISTA, OTRO_CLIENTE
from .test_unit_cases import mensaje

pytestmark = pytest.mark.back("sanic")

REL, DOC, EMPLEADO = "6900000000000000000000e1", "6900000000000000000000d9", "6900000000000000000000e9"


def opt(valor):
    from lkf_addons.accesos.contratistas_contratos import opt as _opt

    return _opt(valor)


@pytest.fixture
def cuenta(accesos_no_api, mocker):
    """Una cuenta en memoria con su relación. `cuenta.doc` es el documento que ya
    tiene (None = no lo tiene) y `cuenta.guardado` lo que se guardó."""
    acc = accesos_no_api
    fr = acc.ctr_f["relaciones_entre_empresas"]
    mocker.patch.object(acc, "DOCUMENTOS_FORM", 1, create=True)
    mocker.patch.object(acc, "RELACIONES_FORM", 2, create=True)
    mocker.patch.object(acc, "CONTRATOS_FORM", 3, create=True)
    c = SimpleNamespace(acc=acc, f=acc.ctr_f["documentos_de_cumplimiento"], doc=None, guardado=None, en_contrato=True)
    rel = {"_id": REL, "answers": {fr["cliente_id"]: CLIENTE, fr["cliente"]: "Cliente",
                                   fr["contratista_id"]: CONTRATISTA, fr["contratista"]: "Contratista"}}
    mocker.patch.object(acc, "_ctr_get", side_effect=lambda form, _id: rel if form == 2 else
                        {"_id": DOC, "answers": c.doc} if form == 1 and c.doc is not None else None)
    mocker.patch.object(acc, "_ctr_find", side_effect=lambda form, *a, **k: {"_id": "x"} if c.en_contrato else None)
    mocker.patch.object(acc, "_sync_puede_escribir", side_effect=lambda *a: c.doc is not None)
    mocker.patch.object(acc, "ctr_empresa_propia", return_value={"_id": CONTRATISTA, "answers": {}})
    mocker.patch.object(acc, "get_umbral_ia", return_value={"umbral": None})
    mocker.patch.object(acc, "_doc_recalcular")
    acc.fondo = mocker.patch.object(acc, "_sync_en_fondo")  # sin esto se anota en la cola real de la cuenta

    def guardar(_form, _id, answers, *_):
        c.guardado = answers
        return "creado"

    mocker.patch.object(acc, "sync_yo_remoto", return_value=SimpleNamespace(upsert=guardar))
    mocker.patch.object(acc, "_ctr_patch", side_effect=guardar)
    return c


def documento(c, decision="Aprobado", versiones=1, **otros):
    f = c.f
    return {
        f["dueno_tipo"]: opt("Empresa"), f["dueno_empresa_id"]: CONTRATISTA,
        f["compartido_con"]: [{f["compartido_con_id"]: CLIENTE, f["compartido_con_nombre"]: "Cliente"},
                              {f["compartido_con_id"]: OTRO_CLIENTE, f["compartido_con_nombre"]: "Otro"}],
        f["aprobaciones"]: [{f["aprobacion_cliente_id"]: CLIENTE, f["aprobacion_decision"]: opt(decision)}],
        f["versiones"]: [{f["version_numero"]: i + 1} for i in range(versiones)],
        **{f[k]: v for k, v in otros.items()}}


def recibir(c, answers):
    return c.acc._sync_in_documento(c.acc, REL, {"documento_id": DOC, "answers": answers})


def decision(c):
    from lkf_addons.accesos.contratistas_contratos import label

    return [label(["Aprobado", "Rechazado", "Pendiente"], x[c.f["aprobacion_decision"]])
            for x in c.guardado[c.f["aprobaciones"]]]


def no_entra(c, answers, dice):
    """`dice`: palabras del aviso, para que otro error no cuente como la regla."""
    with pytest.raises(Exception) as exc:  # LKFException, armada por la instancia
        recibir(c, answers)
    assert dice in mensaje(exc)
    assert c.guardado is None, "Se guardó un documento que se debía rechazar"


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento")
def test_un_contratista_no_puede_mandar_su_documento_ya_aprobado(cuenta):
    """
    La aprobación nunca viene de fuera: un documento nuevo entra Pendiente aunque
    diga Aprobado. Si falla, el contratista entra a la caseta aprobándose solo.
    """
    recibir(cuenta, documento(cuenta, "Aprobado"))
    assert decision(cuenta) == ["Pendiente"]


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento")
def test_una_version_nueva_regresa_el_documento_a_pendiente(cuenta):
    """Lo aprobado fue el archivo anterior."""
    cuenta.doc = documento(cuenta, "Aprobado", versiones=1)
    recibir(cuenta, documento(cuenta, "Aprobado", versiones=2))
    assert decision(cuenta) == ["Pendiente"]


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento")
def test_reenviar_la_misma_version_conserva_la_decision_del_cliente(cuenta):
    """
    Un comentario vuelve a mandar el documento completo. Si falla, comentar borra
    la aprobación.
    """
    cuenta.doc = documento(cuenta, "Aprobado")
    recibir(cuenta, documento(cuenta, "Pendiente"))
    assert decision(cuenta) == ["Aprobado"]


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento")
def test_el_cliente_no_ve_con_quien_mas_se_compartio(cuenta):
    """Los otros clientes del contratista no se le cuentan a este."""
    recibir(cuenta, documento(cuenta))
    assert [x[cuenta.f["compartido_con_id"]] for x in cuenta.guardado[cuenta.f["compartido_con"]]] == [CLIENTE]


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento")
def test_no_entra_un_documento_que_no_se_compartio_con_el_cliente(cuenta):
    """Solo está compartido con otro cliente."""
    no_entra(cuenta, documento(cuenta, compartido_con=[{cuenta.f["compartido_con_id"]: OTRO_CLIENTE}]),
             "no está compartido")


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento")
def test_no_entra_el_documento_de_un_empleado_sin_contrato(cuenta):
    """El empleado no está ligado a ningún contrato con este cliente."""
    cuenta.en_contrato = False
    no_entra(cuenta, documento(cuenta, dueno_tipo=opt("Persona"), dueno_empleado_id=EMPLEADO), "ningún contrato")


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento")
def test_no_se_pisa_el_documento_de_otra_empresa(cuenta):
    """El id que manda ya es de otra empresa en esta cuenta."""
    cuenta.doc = documento(cuenta, dueno_empresa_id=OTRO_CLIENTE)
    no_entra(cuenta, documento(cuenta), "de otra empresa")


def decidir(c, version, valor="Rechazado"):
    f = c.f
    return c.acc._sync_in_decision_documento(c.acc, REL, {
        "documento_id": DOC, "version": version, "comentarios": [],
        "aprobacion": {f["aprobacion_decision"]: opt(valor), f["aprobacion_motivo"]: "Está borroso",
                       # Se intenta decidir a nombre de otro cliente: se ignora.
                       f["aprobacion_cliente_id"]: OTRO_CLIENTE}})


@pytest.mark.unit
@pytest.mark.target("_sync_in_decision_documento")
def test_la_decision_solo_cuenta_para_el_cliente_que_la_manda(cuenta):
    """
    El rechazo llega con su motivo y no toca lo que decidió otro cliente. Si falla,
    un cliente puede aprobar o rechazar a nombre de otro.
    """
    f = cuenta.f
    cuenta.doc = documento(cuenta, aprobaciones=[
        {f["aprobacion_cliente_id"]: CLIENTE, f["aprobacion_decision"]: opt("Pendiente")},
        {f["aprobacion_cliente_id"]: OTRO_CLIENTE, f["aprobacion_decision"]: opt("Aprobado")}])
    decidir(cuenta, version=1)
    por_cliente = {x[f["aprobacion_cliente_id"]]: x[f["aprobacion_decision"]]
                   for x in cuenta.guardado[f["aprobaciones"]]}
    assert por_cliente == {CLIENTE: opt("Rechazado"), OTRO_CLIENTE: opt("Aprobado")}
    assert cuenta.guardado[f["versiones"]][-1][f["version_motivo_rechazo"]] == "Está borroso"


@pytest.mark.unit
@pytest.mark.target("_sync_in_decision_documento")
def test_no_entra_la_decision_de_una_version_anterior(cuenta):
    """
    El cliente revisó la v1 mientras el contratista subía la v2. Si falla, la
    versión nueva queda decidida sin que nadie la viera.
    """
    cuenta.doc = documento(cuenta, "Pendiente", versiones=2)
    with pytest.raises(Exception) as exc:
        decidir(cuenta, version=1, valor="Aprobado")
    assert "versión anterior" in mensaje(exc)
    assert cuenta.guardado is None


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento")
def test_quien_manda_un_documento_no_espera_el_recalculo(cuenta):
    """Con 14 contratos tardaba más de un minuto y detenía lo que iba para otros clientes."""
    recibir(cuenta, documento(cuenta))
    cuenta.acc.fondo.assert_called_once_with((cuenta.acc.sync_recalcular, (CONTRATISTA, CLIENTE), {}))
    cuenta.acc._doc_recalcular.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("_doc_decidido")
def test_aprobar_manda_la_decision_y_luego_recalcula(cuenta, mocker):
    """El recálculo pasaba de 60 s: salía error y la decisión llegaba tarde."""
    acc = cuenta.acc
    mocker.patch.object(acc, "_ctr_find", return_value=[{"_id": REL}])
    conexion = mocker.patch.object(acc, "sync_conexion", return_value={"_id": "con"})
    acc._doc_decidido(DOC, CONTRATISTA, CLIENTE)
    acc.fondo.assert_called_once_with((acc.sync_decision_documento, (DOC,), {}),
                                      (acc.sync_recalcular, (CONTRATISTA, CLIENTE), {}))
    acc._doc_recalcular.assert_not_called()
    # En la misma cuenta no hay a quién avisar y es rápido: se recalcula ahí mismo.
    conexion.return_value = None
    acc._doc_decidido(DOC, CONTRATISTA, CLIENTE)
    acc._doc_recalcular.assert_called_once_with(CONTRATISTA, {CLIENTE})
