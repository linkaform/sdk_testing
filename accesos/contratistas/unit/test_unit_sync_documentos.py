# coding: utf-8

"""Contratistas: documentos y decisiones que llegan de la otra cuenta (sync).

Back: contratistas_sync.py (_sync_in_documento, _sync_in_decision_documento). La
otra cuenta puede mandar cualquier cosa: aquí se cuida qué se le cree. Se corren a
mano (no están en test_unit_cases.py).
"""

import pytest

from ..data.contratistas_data import CLIENTE, CONTRATISTA, OTRO_CLIENTE
from .ayudas_documentos import DOC, REL, documento_sync, opt, recibir
from .test_unit_cases import mensaje

pytestmark = pytest.mark.back("sanic")

EMPLEADO = "6900000000000000000000e9"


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
def test_un_contratista_no_puede_mandar_su_documento_ya_aprobado(cuenta_sync):
    """
    La aprobación nunca viene de fuera: un documento nuevo entra Pendiente aunque
    diga Aprobado. Si falla, el contratista entra a la caseta aprobándose solo.
    """
    recibir(cuenta_sync, documento_sync(cuenta_sync, "Aprobado"))
    assert decision(cuenta_sync) == ["Pendiente"]


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento")
def test_una_version_nueva_regresa_el_documento_a_pendiente(cuenta_sync):
    """Lo aprobado fue el archivo anterior."""
    cuenta_sync.doc = documento_sync(cuenta_sync, "Aprobado", versiones=1)
    recibir(cuenta_sync, documento_sync(cuenta_sync, "Aprobado", versiones=2))
    assert decision(cuenta_sync) == ["Pendiente"]


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento")
def test_reenviar_la_misma_version_conserva_la_decision_del_cliente(cuenta_sync):
    """
    Un comentario vuelve a mandar el documento completo. Si falla, comentar borra
    la aprobación.
    """
    cuenta_sync.doc = documento_sync(cuenta_sync, "Aprobado")
    recibir(cuenta_sync, documento_sync(cuenta_sync, "Pendiente"))
    assert decision(cuenta_sync) == ["Aprobado"]


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento")
def test_el_cliente_no_ve_con_quien_mas_se_compartio(cuenta_sync):
    """Los otros clientes del contratista no se le cuentan a este."""
    recibir(cuenta_sync, documento_sync(cuenta_sync))
    assert [x[cuenta_sync.f["compartido_con_id"]] for x in cuenta_sync.guardado[cuenta_sync.f["compartido_con"]]] == [CLIENTE]


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento")
def test_no_entra_un_documento_que_no_se_compartio_con_el_cliente(cuenta_sync):
    """Solo está compartido con otro cliente."""
    no_entra(cuenta_sync, documento_sync(cuenta_sync, compartido_con=[{cuenta_sync.f["compartido_con_id"]: OTRO_CLIENTE}]),
             "no está compartido")


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento")
def test_no_entra_el_documento_de_un_empleado_sin_contrato(cuenta_sync):
    """El empleado no está ligado a ningún contrato con este cliente."""
    cuenta_sync.en_contrato = False
    no_entra(cuenta_sync, documento_sync(cuenta_sync, dueno_tipo=opt("Persona"), dueno_empleado_id=EMPLEADO), "ningún contrato")


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento")
def test_no_se_pisa_el_documento_de_otra_empresa(cuenta_sync):
    """El id que manda ya es de otra empresa en esta cuenta."""
    cuenta_sync.doc = documento_sync(cuenta_sync, dueno_empresa_id=OTRO_CLIENTE)
    no_entra(cuenta_sync, documento_sync(cuenta_sync), "de otra empresa")


def decidir(c, version, valor="Rechazado"):
    f = c.f
    return c.acc._sync_in_decision_documento(c.acc, REL, {
        "documento_id": DOC, "version": version, "comentarios": [],
        "aprobacion": {f["aprobacion_decision"]: opt(valor), f["aprobacion_motivo"]: "Está borroso",
                       # Se intenta decidir a nombre de otro cliente: se ignora.
                       f["aprobacion_cliente_id"]: OTRO_CLIENTE}})


@pytest.mark.unit
@pytest.mark.target("_sync_in_decision_documento")
def test_la_decision_solo_cuenta_para_el_cliente_que_la_manda(cuenta_sync):
    """
    El rechazo llega con su motivo y no toca lo que decidió otro cliente. Si falla,
    un cliente puede aprobar o rechazar a nombre de otro.
    """
    f = cuenta_sync.f
    cuenta_sync.doc = documento_sync(cuenta_sync, aprobaciones=[
        {f["aprobacion_cliente_id"]: CLIENTE, f["aprobacion_decision"]: opt("Pendiente")},
        {f["aprobacion_cliente_id"]: OTRO_CLIENTE, f["aprobacion_decision"]: opt("Aprobado")}])
    decidir(cuenta_sync, version=1)
    por_cliente = {x[f["aprobacion_cliente_id"]]: x[f["aprobacion_decision"]]
                   for x in cuenta_sync.guardado[f["aprobaciones"]]}
    assert por_cliente == {CLIENTE: opt("Rechazado"), OTRO_CLIENTE: opt("Aprobado")}
    assert cuenta_sync.guardado[f["versiones"]][-1][f["version_motivo_rechazo"]] == "Está borroso"


@pytest.mark.unit
@pytest.mark.target("_sync_in_decision_documento")
def test_no_entra_la_decision_de_una_version_anterior(cuenta_sync):
    """
    El cliente revisó la v1 mientras el contratista subía la v2. Si falla, la
    versión nueva queda decidida sin que nadie la viera.
    """
    cuenta_sync.doc = documento_sync(cuenta_sync, "Pendiente", versiones=2)
    with pytest.raises(Exception) as exc:
        decidir(cuenta_sync, version=1, valor="Aprobado")
    assert "versión anterior" in mensaje(exc)
    assert cuenta_sync.guardado is None


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento")
def test_quien_manda_un_documento_no_espera_el_recalculo(cuenta_sync):
    """Con 14 contratos tardaba más de un minuto y detenía lo que iba para otros clientes."""
    recibir(cuenta_sync, documento_sync(cuenta_sync))
    cuenta_sync.acc.fondo.assert_called_once_with((cuenta_sync.acc.sync_recalcular, (CONTRATISTA, CLIENTE), {}))
    cuenta_sync.acc._doc_recalcular.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("_doc_decidido")
def test_aprobar_manda_la_decision_y_luego_recalcula(cuenta_sync, mocker):
    """El recálculo pasaba de 60 s: salía error y la decisión llegaba tarde."""
    acc = cuenta_sync.acc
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
