# coding: utf-8

"""Contratistas: seguimiento de 2612-1869 en Sanic.

- La sync entre cuentas en fondo reintenta cuando la otra cuenta no responde
  o responde 5xx (antes solo quedaba en el log y el cliente se quedaba
  desactualizado). Back: contratistas_sync.py.
- El filtro Perfil de la bitácora (get_filters_in_and_out) trae "Contratista"
  igual que filters.py de modules. Back: service.py.

Unitarios de la sección que no están en test_unit_cases.py (máximo 10):
se corren a mano.
"""

import threading

import pytest
import requests

pytestmark = pytest.mark.back("sanic")

SYNC = "lkf_addons.accesos.contratistas_sync"


def fallas(*errores, ok="listo"):
    """fn que lanza los errores en orden y luego regresa `ok`; cuenta llamadas."""
    pendientes = list(errores)

    def fn(doc):
        fn.llamadas += 1
        if pendientes:
            raise pendientes.pop(0)
        return ok

    fn.llamadas = 0
    return fn


@pytest.mark.unit
@pytest.mark.target("LlamadaRemota.llamar")
def test_la_llamada_remota_dice_si_la_otra_cuenta_no_respondio_o_con_que_status(mocker):
    """
    La sync decide si reintenta con el status de la otra cuenta: red o timeout
    salen como SyncError(red=True) y un rechazo trae su código HTTP. Si falla,
    un error de red tumba el hilo sin reintento o un 4xx se reintenta en vano.
    """
    from lkf_addons.accesos.contratistas_sync import LlamadaRemota, SyncError

    settings = mocker.Mock(config={"PROTOCOL": "https", "HOST": "x"})
    llamada = LlamadaRemota(settings, "126", "u", "k")
    llamada._jwt, llamada._script_id = "jwt", 1

    mocker.patch(f"{SYNC}.requests.post", side_effect=requests.ConnectionError("sin red"))
    with pytest.raises(SyncError) as e:
        llamada.llamar("sync_documento", {})
    assert e.value.red and e.value.status is None

    mocker.patch(f"{SYNC}.requests.post", side_effect=requests.Timeout("180 s"))
    with pytest.raises(SyncError) as e:
        llamada.llamar("sync_documento", {})
    assert e.value.red

    for status in (503, 400):
        mocker.patch(f"{SYNC}.requests.post", return_value=mocker.Mock(
            status_code=status, json=mocker.Mock(return_value={"error": "x"}), text="x"))
        with pytest.raises(SyncError) as e:
            llamada.llamar("sync_documento", {})
        assert e.value.status == status and not e.value.red


@pytest.mark.unit
@pytest.mark.target("LlamadaRemota._login")
def test_el_login_y_la_lista_de_scripts_traen_el_status_de_la_otra_cuenta(mocker):
    """
    Antes de llamar al script, la sync entra a la otra cuenta y busca
    sync_sdk.py. Un 5xx ahí es pasajero (se reintenta); credenciales malas o
    el script sin compartir no. Si falla, una caída de la otra cuenta se toma
    como "no tiene sync_sdk.py compartido" y no se reintenta.
    """
    from lkf_addons.accesos.contratistas_sync import LlamadaRemota, SyncError

    def resp(status, j=None):
        return mocker.Mock(status_code=status, content=b"x", json=mocker.Mock(
            return_value=j or {}, side_effect=None if j is not None else ValueError("html")))

    settings = mocker.Mock(config={"PROTOCOL": "https", "HOST": "x"})
    for status in (502, 401):
        mocker.patch(f"{SYNC}.requests.post", return_value=resp(status))
        with pytest.raises(SyncError) as e:
            LlamadaRemota(settings, "126", "u", "k").llamar("sync_documento", {})
        assert e.value.status == status

    mocker.patch(f"{SYNC}.requests.post", return_value=resp(200, {"jwt": "j", "user": {"id": 1}}))
    for status, objetos in ((503, []), (200, [{"name": "otro.py", "id": 9}])):
        mocker.patch(f"{SYNC}.requests.get", return_value=resp(status, {"objects": objetos}))
        with pytest.raises(SyncError) as e:
            LlamadaRemota(settings, "126", "u", "k").llamar("sync_documento", {})
        assert e.value.status == status


def revisar_que_reintenta(acc, mocker, **error):
    """
    Si la otra cuenta tarda o se cae un momento, la sync en fondo espera 5 s y
    vuelve a mandar; a la segunda pasa. Si falla, el cliente se queda
    desactualizado hasta el siguiente cambio.
    """
    from lkf_addons.accesos.contratistas_sync import SyncError

    dormir = mocker.patch(f"{SYNC}.time").sleep
    fn = fallas(SyncError("no respondió", **error))

    assert acc._sync_seguro(fn, "d1", reintentos=True) == "listo"
    assert fn.llamadas == 2
    dormir.assert_called_once_with(5)


@pytest.mark.unit
@pytest.mark.target("_sync_seguro")
def test_la_sync_en_fondo_reintenta_si_no_hubo_red(accesos_no_api, mocker):
    """Sin red o timeout."""
    revisar_que_reintenta(accesos_no_api, mocker, red=True)


@pytest.mark.unit
@pytest.mark.target("_sync_seguro")
def test_la_sync_en_fondo_reintenta_si_la_otra_cuenta_responde_503(accesos_no_api, mocker):
    """Un 5xx es pasajero."""
    revisar_que_reintenta(accesos_no_api, mocker, status=503)


def revisar_que_no_reintenta(acc, mocker, error):
    """
    Un 4xx (la otra cuenta lo rechazó) o un error de aquí no cambia por volver
    a intentarlo: un solo intento y queda en el log. Si falla, la fila de
    syncs se detiene 2.5 min por algo que nunca va a pasar.
    """
    dormir = mocker.patch(f"{SYNC}.time").sleep
    fn = fallas(error)

    assert "error" in acc._sync_seguro(fn, "d1", reintentos=True)
    assert fn.llamadas == 1
    dormir.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("_sync_seguro")
def test_un_rechazo_de_la_otra_cuenta_no_se_reintenta(accesos_no_api, mocker):
    """Un 400."""
    from lkf_addons.accesos.contratistas_sync import SyncError

    revisar_que_no_reintenta(accesos_no_api, mocker, SyncError("rechazó", status=400))


@pytest.mark.unit
@pytest.mark.target("_sync_seguro")
def test_un_error_de_aqui_no_se_reintenta(accesos_no_api, mocker):
    """No es de la otra cuenta."""
    revisar_que_no_reintenta(accesos_no_api, mocker, KeyError("campo"))


@pytest.mark.unit
@pytest.mark.target("_sync_seguro")
def test_la_sync_se_rinde_tras_tres_reintentos(accesos_no_api, mocker):
    """
    Si la otra cuenta sigue sin responder, son 3 reintentos (5, 30 y 120 s) y
    se rinde con {"error": ...}. Si falla, el hilo se queda reintentando para
    siempre con la fila tomada.
    """
    from lkf_addons.accesos.contratistas_sync import SyncError

    dormir = mocker.patch(f"{SYNC}.time").sleep
    fn = fallas(*[SyncError("caída", status=503) for _ in range(10)])

    out = accesos_no_api._sync_seguro(fn, "d1", reintentos=True)
    assert out == {"error": "caída", "pasajero": True}
    assert fn.llamadas == 4
    assert [c.args[0] for c in dormir.call_args_list] == [5, 30, 120]


@pytest.mark.unit
@pytest.mark.target("_sync_seguro")
def test_la_sync_en_linea_no_reintenta(accesos_no_api, mocker):
    """
    _sync_seguro también se llama dentro del request (reenvío de documentos,
    hilo de la IA): ahí no espera, un solo intento. Si falla, el request se
    bloquea hasta 2.5 min.
    """
    from lkf_addons.accesos.contratistas_sync import SyncError

    dormir = mocker.patch(f"{SYNC}.time").sleep
    fn = fallas(SyncError("caída", red=True))

    assert "error" in accesos_no_api._sync_seguro(fn, "d1")
    assert fn.llamadas == 1
    dormir.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("_sync_en_fondo")
def test_el_sync_en_fondo_usa_los_reintentos(accesos_no_api, mocker):
    """
    _sync_en_fondo es la que activa los reintentos y mantiene el orden: el
    segundo paso corre después de que el primero pasó al reintentar. Si falla,
    los reintentos nunca se usan.
    """
    from lkf_addons.accesos.contratistas_sync import SyncError

    mocker.patch(f"{SYNC}.time")  # solo ahí: el sleep global lo usan los hilos de Mongo
    hechos, fin = [], threading.Event()
    primero = fallas(SyncError("caída", status=503))

    def despues(doc):
        hechos.append(("despues", primero.llamadas))
        fin.set()

    accesos_no_api._sync_en_fondo((primero, ("d1",), {}), (despues, ("d1",), {}))
    assert fin.wait(5), "El segundo paso no corrió"
    assert hechos == [("despues", 2)]


def veces_que_sale_contratista(acc, mocker, perfiles, forma, en_bitacora):
    """
    2612-1869 agregó "Contratista" al filtro Perfil de la bitácora en
    filters.py de modules; la copia de Sanic se quedó sin él. Ahora las dos
    dicen lo mismo: sale solo en cuentas con contratistas y con entradas de
    contratista, una sola vez. Si falla, el filtro de Sanic no deja ver las
    entradas de contratistas.
    """
    mocker.patch.object(acc, "get_profiles", return_value=perfiles)
    mocker.patch.object(acc, "get_in_and_out_status", return_value=["entrada"])
    mocker.patch.object(acc, "get_employees_names", return_value=[])
    mocker.patch.object(acc, "lkm", mocker.Mock(form_id=mocker.Mock(return_value=forma)))
    mocker.patch.object(acc, "cr", mocker.Mock(find_one=mocker.Mock(
        return_value={"_id": "x"} if en_bitacora else None)))

    opciones = [o["value"] for f in acc.get_filters_in_and_out() if f.get("key") == "perfil_visita"
                for o in f["options"]]
    return opciones.count("Contratista")


@pytest.mark.unit
@pytest.mark.target("get_filters_in_and_out")
def test_el_filtro_perfil_no_trae_contratista_en_una_cuenta_sin_contratistas(accesos_no_api, mocker):
    """No existe la forma."""
    assert veces_que_sale_contratista(accesos_no_api, mocker, ["Visita"], None, True) == 0


@pytest.mark.unit
@pytest.mark.target("get_filters_in_and_out")
def test_el_filtro_perfil_no_trae_contratista_si_ninguno_ha_entrado(accesos_no_api, mocker):
    """Con la forma, pero sin entradas de contratista."""
    assert veces_que_sale_contratista(accesos_no_api, mocker, ["Visita"], 501, False) == 0


@pytest.mark.unit
@pytest.mark.target("get_filters_in_and_out")
def test_el_filtro_perfil_trae_contratista_si_ya_entro_alguno(accesos_no_api, mocker):
    """Con la forma y con entradas."""
    assert veces_que_sale_contratista(accesos_no_api, mocker, ["Visita"], 501, True) == 1


@pytest.mark.unit
@pytest.mark.target("get_filters_in_and_out")
def test_el_filtro_perfil_no_repite_contratista(accesos_no_api, mocker):
    """Ya venía en los perfiles de la cuenta."""
    assert veces_que_sale_contratista(accesos_no_api, mocker, ["Visita", "Contratista"], 501, True) == 1


@pytest.mark.unit
@pytest.mark.target("_sync_seguro")
def test_un_registro_ocupado_se_reintenta_en_segundos(accesos_no_api, mocker):
    """Dos clientes decidieron el mismo documento a la vez: la segunda decisión tardaba 10 min."""
    from lkf_addons.accesos.contratistas_sync import OCUPADO, SyncError

    mocker.patch(f"{SYNC}.time")
    alla = fallas(SyncError("rechazó", status=400), ok="no llega")
    assert accesos_no_api._sync_seguro(alla, "d1", reintentos=True)["error"] and alla.llamadas == 1
    for error in (SyncError(f"La cuenta 10 rechazó decision_documento: {OCUPADO} 6b2c", status=400),
                  Exception(f"No se pudo actualizar el contrato: {OCUPADO} 6b04")):
        fn = fallas(error)
        assert accesos_no_api._sync_seguro(fn, "d1", reintentos=True) == "listo" and fn.llamadas == 2


@pytest.mark.unit
@pytest.mark.target("SyncRemoto.upsert")
def test_guardar_un_registro_ocupado_tambien_se_reintenta(mocker):
    """El documento que llega de otra cuenta se guarda con SyncRemoto, que no repetía el texto de LinkaForm."""
    from lkf_addons.accesos.contratistas_sync import OCUPADO, SyncError, SyncRemoto, _reintentable

    remoto = SyncRemoto.__new__(SyncRemoto)
    remoto.account_id, remoto.api = 10, mocker.Mock()
    mocker.patch.object(remoto, "_metadata", return_value={})
    for texto, espera in ((f"{OCUPADO} 6b2c", True), ("campo inválido", False)):
        remoto.api.patch_record.return_value = {"status_code": 400, "json": {"error": texto}}
        with pytest.raises(SyncError) as e:
            remoto.reemplazar(1, "d1", {})
        assert _reintentable(e.value) is espera
