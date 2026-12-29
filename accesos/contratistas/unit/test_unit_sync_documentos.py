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


AHORA = "2026-06-15 12:00:00"


def fechas_guardadas(c, mocker, llegan, tenia=None):
    """Fechas de subida que quedan en la cuenta del cliente. Deciden qué documento cuenta en la
    caseta: si falla, el contratista deja uno viejo siempre primero mandando otra fecha."""
    f = c.f
    mocker.patch.object(c.acc, "_doc_ahora", return_value=AHORA)

    def con_fechas(fechas):
        return documento_sync(c, versiones=[{f["version_numero"]: n, f["version_fecha"]: x} for n, x in enumerate(fechas, 1)])

    c.doc = con_fechas(tenia) if tenia else None
    recibir(c, con_fechas(llegan))
    return [v.get(f["version_fecha"]) for v in c.guardado[f["versiones"]]]


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento", "fecha_subida")
def test_la_fecha_de_subida_que_llega_se_conserva(cuenta_sync, mocker):
    """Llegan en lotes: con la hora de llegada no se sabría cuál se subió después."""
    assert fechas_guardadas(cuenta_sync, mocker, ["2026-02-01 10:00:00"]) == ["2026-02-01 10:00:00"]


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento", "fecha_subida")
def test_una_subida_reciente_desde_otra_zona_horaria_se_conserva(cuenta_sync, mocker):
    """En Cancún es una hora más: no es una fecha futura."""
    assert fechas_guardadas(cuenta_sync, mocker, ["2026-06-15 12:59:00"]) == ["2026-06-15 12:59:00"]


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento")
def test_reenviar_corrige_una_fecha_futura_ya_guardada(cuenta_sync, mocker):
    """Si se quedara, el documento subiría al primer lugar al llegar ese día."""
    assert fechas_guardadas(cuenta_sync, mocker, ["2026-02-01 10:00:00"], tenia=["2027-01-15 00:00:00"]) == ["2026-02-01 10:00:00"]


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento")
def test_reenviar_no_le_pone_fecha_de_hoy_a_una_version_vieja(cuenta_sync, mocker):
    """Ninguna fecha sirve: sin ella cuenta la de creación. Con la de hoy quedaría delante del vigente."""
    futura = ["2027-01-15 00:00:00"]
    assert fechas_guardadas(cuenta_sync, mocker, futura, tenia=futura) == [None]


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento", "fecha_subida")
def test_una_fecha_de_subida_futura_se_cambia_por_la_de_llegada(cuenta_sync, mocker):
    """Con ella el documento quedaría primero. Dos días ya no los explica otra zona horaria."""
    assert fechas_guardadas(cuenta_sync, mocker, ["2026-06-17 12:00:00"]) == [AHORA]


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento", "fecha_subida")
def test_una_fecha_de_subida_que_no_se_entiende_se_cambia_por_la_de_llegada(cuenta_sync, mocker):
    """Como texto, "zzz" va después de cualquier fecha."""
    assert fechas_guardadas(cuenta_sync, mocker, ["zzz"]) == [AHORA]


@pytest.mark.unit
@pytest.mark.target("_sync_guardar_documento")
def test_reenviar_no_cambia_la_fecha_de_una_version_que_ya_estaba(cuenta_sync, mocker):
    """Solo la versión nueva trae su fecha."""
    assert fechas_guardadas(cuenta_sync, mocker, ["2026-06-14 10:00:00", "2026-06-15 10:00:00"],
                            tenia=["2026-02-01 10:00:00"]) == ["2026-02-01 10:00:00", "2026-06-15 10:00:00"]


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
