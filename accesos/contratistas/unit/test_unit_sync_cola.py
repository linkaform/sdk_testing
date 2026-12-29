# coding: utf-8

"""Contratistas: la cola guardada de la sincronización entre cuentas.

Lo que no se pudo mandar vivía solo en memoria: un reinicio de Sanic lo perdía.
También los envíos por lote, la renovación de la sesión y los contratos de una
conexión suspendida. Se corren a mano (no están en test_unit_cases.py).
"""

import threading
from datetime import datetime, timedelta

import pytest

pytestmark = pytest.mark.back("sanic")

SYNC = "lkf_addons.accesos.contratistas_sync"
CON = {"_id": "con1", "answers": {}}


class Coleccion:
    """Lo mínimo de Mongo que usa la cola. Sobrevive al servicio, como la de verdad."""

    def __init__(self):
        self.docs = {}

    def replace_one(self, q, doc, upsert=False):
        self.docs[q["_id"]] = {"_id": q["_id"], **doc}

    def _este(self, q):
        d = self.docs.get(q["_id"])
        plano = {**d, **{f"va.{k}": v for k, v in (d.get("va") or {}).items()}} if d else {}
        return d if d and all(d[k] <= v["$lte"] if isinstance(v, dict) else plano.get(k) == v for k, v in q.items()) else None

    def find_one(self, q):
        d = self._este(q)
        return dict(d) if d else None

    def find_one_and_update(self, q, cambio):
        antes = self.find_one(q)
        self.update_one(q, cambio)
        return antes

    def update_one(self, q, cambio, upsert=False):
        d = self._este(q)
        if d:
            d.update(cambio["$set"])

    def delete_one(self, q):
        if self._este(q):
            del self.docs[q["_id"]]

    def find(self, q, campos=None):
        self.listos = [d for d in self.docs.values() if all(d[k] <= v["$lte"] for k, v in q.items())]
        return self

    def sort(self, orden):
        return sorted(self.listos, key=lambda d: [d[k] for k, _ in orden])


def paso(acc, nombre, efecto):
    """Pone `efecto` como método de la cuenta, para que la cola lo reconozca."""
    def fn(self, *args, **kw):
        fn.llamadas.append(args)
        return efecto(*args)

    fn.llamadas, fn.__name__ = [], nombre
    setattr(acc, nombre, fn.__get__(acc))
    return fn


@pytest.fixture
def cuenta(accesos_no_api, mocker):
    accesos_no_api.__dict__["_sync_cola"] = Coleccion()
    accesos_no_api.CONEXIONES_FORM = 9
    mocker.patch.object(accesos_no_api, "net")  # sync_atorados
    mocker.patch(f"{SYNC}.time")
    mocker.patch("lkf_addons.accesos.contratistas_sync_cola.time")
    return accesos_no_api


def envejecer(acc, clave):
    """Como si el envío llevara un rato en la cola: lo recién anotado no se retoma."""
    acc._cola().docs[clave]["creado"] -= timedelta(minutes=5)


def caida(*_):
    from lkf_addons.accesos.contratistas_sync import SyncError

    raise SyncError("no respondió", red=True)


def contesta(error):
    """La otra cuenta responde 400 con ese error."""
    def fn(*_):
        from lkf_addons.accesos.contratistas_sync import SyncError

        raise SyncError("rechazó", {"error": error}, status=400)
    return fn


def en_fondo(acc, mocker, *pasos):
    """Corre _sync_en_fondo y espera a su hilo."""
    hilos = []
    real = threading.Thread

    def crear(*a, **k):
        hilos.append(real(*a, **k))
        return hilos[-1]

    mocker.patch(f"{SYNC}.threading.Thread", side_effect=crear)
    acc._sync_en_fondo(*pasos)
    for h in hilos:
        h.join(5)
        assert not h.is_alive()


@pytest.mark.unit
@pytest.mark.target("_sync_en_fondo", "sync_retomar")
def test_lo_que_no_se_pudo_mandar_se_retoma_despues(cuenta, mocker):
    """
    La otra cuenta no responde ni con los reintentos: queda guardado y la
    siguiente vuelta lo manda. Si falla, el cliente se queda sin el cambio.
    """
    paso(cuenta, "sync_documento", caida)
    en_fondo(cuenta, mocker, (cuenta.sync_documento, ("d1",), {}))
    fila = cuenta._cola().docs["sync_documento:d1"]
    assert fila["intentos"] == 1 and fila["proximo"] > datetime.utcnow()
    assert cuenta.sync_retomar() == 0, "Se insistió antes de tiempo"

    fila["proximo"] = datetime.utcnow() - timedelta(seconds=1)
    envejecer(cuenta, "sync_documento:d1")
    bien = paso(cuenta, "sync_documento", lambda *_: [])
    assert cuenta.sync_retomar() == 1
    assert bien.llamadas == [("d1",)] and cuenta._cola().docs == {}


@pytest.mark.unit
@pytest.mark.target("_sync_en_fondo", "sync_retomar")
def test_un_reinicio_a_medias_no_pierde_el_envio(cuenta, mocker):
    """El proceso muere antes de mandar: el paso ya estaba guardado."""
    bien = paso(cuenta, "sync_personal_a_cliente", lambda *_: {})
    mocker.patch(f"{SYNC}.threading.Thread")  # el hilo nunca corre
    cuenta._sync_en_fondo((cuenta.sync_personal_a_cliente, ("c1",), {}))
    assert bien.llamadas == []
    envejecer(cuenta, "sync_personal_a_cliente:c1")
    assert cuenta.sync_retomar() == 1 and bien.llamadas == [("c1",)]


@pytest.mark.unit
@pytest.mark.target("sync_retomar")
def test_la_vuelta_no_repite_lo_que_se_acaba_de_anotar(cuenta):
    """Lo está mandando su propio hilo, quizá en otro servidor: se mandaría dos veces."""
    fn = paso(cuenta, "sync_documento", lambda *_: [])
    clave = cuenta._cola_anotar(cuenta.sync_documento, ("d1",), {})
    assert cuenta.sync_retomar() == 0 and fn.llamadas == []
    envejecer(cuenta, clave)
    assert cuenta.sync_retomar() == 1


@pytest.mark.unit
@pytest.mark.target("_sync_en_fondo", "_cola_sin_fila")
def test_si_no_se_puede_tomar_la_fila_el_envio_se_queda_y_lo_dice(cuenta, mocker):
    """El hilo moría sin dejar rastro y nadie sabía en qué servidor pasó."""
    fila = mocker.patch(f"{SYNC}._SYNC_FILA")
    fila.acquire.side_effect = PermissionError("sin permiso")
    fn = paso(cuenta, "sync_documento", lambda *_: [])
    en_fondo(cuenta, mocker, (cuenta.sync_documento, ("d1",), {}))
    va = cuenta._cola().docs["sync_documento:d1"]["va"]
    assert fn.llamadas == [] and "sin permiso" in va["en"] and va["contenedor"]
    fila.release.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("_cola_correr")
def test_mientras_uno_manda_otro_servidor_no_lo_repite(cuenta):
    """Dos envíos a la vez pueden dejar en el cliente la versión vieja."""
    clave = "sync_documento:d1"

    otro_servidor = []

    def otro(*_):
        envejecer(cuenta, clave)  # un envío lento, ya pasó el margen de lo recién anotado
        otro_servidor.extend([cuenta.sync_retomar(), cuenta._cola_correr(clave, retomado=True)])
        return []

    fn = paso(cuenta, "sync_documento", otro)
    cuenta._cola_anotar(cuenta.sync_documento, ("d1",), {})
    cuenta._cola_correr(clave)
    assert otro_servidor == [0, False]
    assert len(fn.llamadas) == 1 and cuenta._cola().docs == {}


@pytest.mark.unit
@pytest.mark.target("sync_retomar", "_cola_contar_atorado")
def test_lo_que_se_rescata_deja_dicho_donde_se_quedo(cuenta, mocker):
    """El renglón se borra al mandarse. Contarlo nunca impide el envío, ni uno de antes sin ese dato."""
    atorados = cuenta.net.get_collections.return_value
    atorados.update_one.side_effect = Exception("sin permiso")
    fn = paso(cuenta, "sync_documento", lambda *_: [])
    for doc in ("d1", "d2"):
        envejecer(cuenta, cuenta._cola_anotar(cuenta.sync_documento, (doc,), {}))
    del cuenta._cola().docs["sync_documento:d2"]["va"]
    assert cuenta.sync_retomar() == 2 and len(fn.llamadas) == 2
    assert atorados.update_one.call_count == 1
    assert atorados.update_one.call_args.args[0]["_id"].endswith(":en la fila")


@pytest.mark.unit
@pytest.mark.target("_sync_en_fondo")
def test_lo_que_la_otra_cuenta_rechaza_no_se_repite(cuenta, mocker):
    """Un rechazo no cambia por insistir."""
    fn = paso(cuenta, "sync_documento", contesta({"exception": {"msg": ["no está compartido"], "status_code": 403}}))
    en_fondo(cuenta, mocker, (cuenta.sync_documento, ("d1",), {}))
    assert len(fn.llamadas) == 1 and cuenta._cola().docs == {}


@pytest.mark.unit
@pytest.mark.target("_es_rechazo", "_cola_correr")
def test_si_alla_sanic_esta_apagado_el_envio_se_queda(cuenta, mocker):
    """
    El runner contesta 400 aunque lo que falló sea su Sanic (reinicio de un
    deploy). Si se toma como rechazo, el cambio se pierde.
    """
    def mongo(*_):
        raise RuntimeError("cambio de primario")

    for falla in (contesta("Connection refused"), contesta({"exception": {"status_code": 500}}), mongo):
        paso(cuenta, "sync_documento", falla)
        en_fondo(cuenta, mocker, (cuenta.sync_documento, ("d1",), {}))
        assert cuenta._cola().docs["sync_documento:d1"]["intentos"] == 1


@pytest.mark.unit
@pytest.mark.target("_cola_correr")
def test_otro_worker_no_repite_lo_que_acaba_de_fallar(cuenta):
    """Cuatro workers con la misma lista tenían la fila ocupada media hora."""
    fn = paso(cuenta, "sync_documento", caida)
    clave = cuenta._cola_anotar(cuenta.sync_documento, ("d1",), {})
    assert cuenta._cola_correr(clave) is True
    assert cuenta._cola_correr(clave) is False
    assert len(fn.llamadas) == 1


@pytest.mark.unit
@pytest.mark.target("sync_documento")
def test_un_cliente_caido_no_deja_sin_documento_a_los_demas(cuenta, mocker):
    """El que respondió lo recibe y el envío se queda para el otro."""
    from lkf_addons.accesos.contratistas_sync import SyncError

    cuenta.DOCUMENTOS_FORM = 1
    mocker.patch.object(cuenta, "_ctr_get", return_value={"answers": {}})
    mocker.patch.object(cuenta, "_eqv_answers_para", return_value=lambda a: a or {})  # test_unit_equivalencias.py
    mocker.patch.object(cuenta, "_sync_relacion_de")
    mocker.patch.object(cuenta, "_sync_conexiones_doc", return_value=[("con1", "cli1"), ("con2", "cli2")])
    llamar = mocker.patch.object(cuenta, "sync_llamar", side_effect=[SyncError("caída", red=True), {}])
    with pytest.raises(SyncError):
        cuenta.sync_documento("d1")
    assert [c.args[0] for c in llamar.call_args_list] == ["con1", "con2"]


@pytest.mark.unit
@pytest.mark.target("_cola_correr")
def test_un_cambio_que_llega_mientras_se_manda_no_se_borra(cuenta, mocker):
    """El usuario edita otra vez a medio envío: ese segundo cambio también va."""
    def editar(*_):
        cuenta._cola_anotar(cuenta.sync_documento, ("d1",), {})

    paso(cuenta, "sync_documento", editar)
    clave = cuenta._cola_anotar(cuenta.sync_documento, ("d1",), {})
    cuenta._cola_correr(clave)
    assert clave in cuenta._cola().docs


@pytest.mark.unit
@pytest.mark.target("_cola_correr")
def test_despues_de_un_mes_se_descarta(cuenta):
    """Una cuenta que ya no existe no se intenta para siempre."""
    paso(cuenta, "sync_documento", caida)
    clave = cuenta._cola_anotar(cuenta.sync_documento, ("d1",), {})
    cuenta._cola().docs[clave]["creado"] -= timedelta(days=31)
    cuenta._cola_correr(clave)
    assert cuenta._cola().docs == {}


@pytest.mark.unit
@pytest.mark.target("_cola_anotar")
def test_si_la_cola_no_se_puede_guardar_se_manda_igual(cuenta, mocker):
    """Sin Mongo se comporta como antes."""
    mocker.patch.object(cuenta._cola(), "replace_one", side_effect=Exception("sin permiso"))
    bien = paso(cuenta, "sync_documento", lambda *_: [])
    en_fondo(cuenta, mocker, (cuenta.sync_documento, ("d1",), {}))
    assert bien.llamadas == [("d1",)]


@pytest.mark.unit
@pytest.mark.target("sync_vigilar_cola")
def test_en_desarrollo_no_se_vigila_la_cola(cuenta, monkeypatch):
    """La máquina de un dev apunta a cuentas reales con código sin publicar."""
    monkeypatch.setenv("USE_LOCAL_SETTINGS", "1")
    assert cuenta.sync_vigilar_cola() is None


# ------------------------------------------------------------------- lotes

@pytest.mark.unit
@pytest.mark.target("_sync_documentos_en_lote")
def test_los_documentos_van_de_diez_en_diez(cuenta, mocker):
    """El que ya no existe aquí se omite y el que rechazan no cuenta."""
    cuenta.DOCUMENTOS_FORM = 1
    mocker.patch.object(cuenta, "_ctr_get", side_effect=lambda form, rid: None if rid == "d3" else {"answers": {"x": rid}})
    mocker.patch.object(cuenta, "_eqv_answers_para", return_value=lambda a: a)  # test_unit_equivalencias.py
    llamar = mocker.patch.object(cuenta, "sync_llamar", side_effect=lambda con, op, p: {
        "lote": {x["documento_id"]: {"error": "no"} if x["documento_id"] == "d0" else {} for x in p["lote"]}})
    assert cuenta._sync_documentos_en_lote(CON, [f"d{n}" for n in range(12)], ["b1"]) == 11
    lotes = [c.args[2]["lote"] for c in llamar.call_args_list]
    assert [len(x) for x in lotes] == [9, 3]
    assert lotes[0][1] == {"documento_id": "d1", "borrar": False, "answers": {"x": "d1"}}
    assert lotes[1][-1] == {"documento_id": "b1", "borrar": True, "answers": {}}


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento")
def test_un_lote_se_guarda_y_se_recalcula_una_vez(cuenta, mocker):
    """
    Antes cada documento recalculaba el contrato (20 a 35 s). Si falla, el
    lote pasa de los 60 s de Sanic o un documento malo detiene a los demás.
    """
    def guardar(yo, rel, p):
        if p["documento_id"] == "malo":
            raise Exception("es de otra empresa")
        return {"documento": p["documento_id"], "accion": "creado"}, "ctr1", "cli1"

    mocker.patch.object(cuenta, "_sync_guardar_documento", side_effect=guardar)
    directo = mocker.patch.object(cuenta, "_doc_recalcular")
    fondo = mocker.patch.object(cuenta, "_sync_en_fondo")
    out = cuenta._sync_in_documento(cuenta, "rel1", {"lote": [{"documento_id": i} for i in ("d1", "malo", "d2")]})
    assert out["lote"]["d2"]["accion"] == "creado" and "otra empresa" in out["lote"]["malo"]["error"]
    fondo.assert_called_once_with((cuenta.sync_recalcular, ("ctr1", "cli1"), {}))
    directo.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("sync_recalcular", "sync_recalcular_contrato")
def test_el_recalculo_deja_pasar_otros_envios_entre_contratos(cuenta, mocker):
    """Con un solo paso para todos los contratos, la siguiente decisión esperaba minutos."""
    mocker.patch.object(cuenta, "_ctr_find", side_effect=[[{"_id": "r1"}], [{"_id": "c1"}, {"_id": "c2"}]])
    fondo = mocker.patch.object(cuenta, "_sync_en_fondo")
    cuenta.sync_recalcular("ctr1", "cli1")
    assert [c.args for c in fondo.call_args_list] == [
        ((cuenta.sync_recalcular_contrato, ("c1",), {}),), ((cuenta.sync_recalcular_contrato, ("c2",), {}),)]


@pytest.mark.unit
@pytest.mark.target("sync_recalcular_contrato")
def test_el_recalculo_de_un_contrato_pide_el_de_su_relacion_y_se_repite_si_no_se_mando(cuenta, mocker):
    """El % de la relación cuenta las filas ya recalculadas; si el contratista no respondió, no se da por hecho."""
    yo = mocker.patch.object(cuenta, "sync_yo").return_value
    campo = cuenta.ctr_f["contratos_de_servicio"]["relacion_id"]
    mocker.patch.object(cuenta, "_ctr_get", return_value={"_id": "c1", "answers": {campo: "r1"}})
    fondo = mocker.patch.object(cuenta, "_sync_en_fondo")
    for sync in ({"filas": 3}, None, {"error": "lo rechazó"}):
        fondo.reset_mock()
        yo.recalcular_contrato.return_value = {"sync": sync}
        cuenta.sync_recalcular_contrato("c1")
        fondo.assert_called_once_with((cuenta.sync_recalcular_relacion, ("r1",), {}))
    fondo.reset_mock()
    yo.recalcular_contrato.return_value = {"sync": {"error": "no respondió", "pasajero": True}}
    with pytest.raises(RuntimeError, match="no respondió"):
        cuenta.sync_recalcular_contrato("c1")
    fondo.assert_called_once()


# ------------------------------------------------------------------- sesión

@pytest.mark.unit
@pytest.mark.target("LlamadaRemota.llamar")
def test_una_sesion_rechazada_se_renueva_una_vez(mocker):
    """La sesión dura 60 días: al vencer, la sync fallaba hasta reiniciar Sanic."""
    from lkf_addons.accesos.contratistas_sync import LlamadaRemota, SyncError

    def resp(status, j):
        return mocker.Mock(status_code=status, content=b"x", text="x", json=mocker.Mock(return_value=j))

    llamada = LlamadaRemota(mocker.Mock(config={}), "126", "u", "k")
    llamada._jwt, llamada._script_id = "viejo", 1
    entrar = resp(200, {"jwt": "nuevo", "user": {"id": 1}})
    post = mocker.patch(f"{SYNC}.requests.post", side_effect=[resp(401, {}), entrar, resp(200, {"data": "ok"})])
    assert llamada.llamar("ping", {}) == "ok"
    assert post.call_args.kwargs["headers"] == {"Authorization": "Bearer nuevo"}

    mocker.patch(f"{SYNC}.requests.post", side_effect=[resp(401, {}), entrar, resp(401, {})])
    with pytest.raises(SyncError):
        llamada.llamar("ping", {})


@pytest.mark.unit
@pytest.mark.target("LlamadaRemota._login")
def test_la_sesion_se_renueva_antes_de_vencer(mocker):
    """A las 12 horas se vuelve a entrar; antes se reusa."""
    from lkf_addons.accesos.contratistas_sync import VIDA_SESION, LlamadaRemota

    reloj = mocker.patch(f"{SYNC}.time")
    reloj.monotonic.return_value = 0
    post = mocker.patch(f"{SYNC}.requests.post", return_value=mocker.Mock(
        status_code=200, content=b"x", json=mocker.Mock(return_value={"jwt": "j", "user": {"id": 1}})))
    llamada = LlamadaRemota(mocker.Mock(config={}), "126", "u", "k")
    llamada._login()
    reloj.monotonic.return_value = VIDA_SESION - 1
    llamada._login()
    assert post.call_count == 1
    reloj.monotonic.return_value = VIDA_SESION + 1
    llamada._login()
    assert post.call_count == 2


# ------------------------------------------------------- suspendida y cálculo

@pytest.mark.unit
@pytest.mark.target("sync_es_espejo")
def test_un_contrato_del_cliente_lo_sigue_siendo_con_la_conexion_suspendida(cuenta, mocker):
    """Si falla, el contratista lo recalcula sin los requerimientos y sale vigente
    un contrato que el cliente ya canceló. Mandar datos sí exige que esté Aceptada."""
    from lkf_addons.accesos.contratistas_sync import _opt

    fx = cuenta.ctr_f["conexiones_entre_cuentas"]
    buscar = mocker.patch.object(cuenta, "_ctr_find", return_value=CON)
    cuenta.sync_es_espejo({cuenta.ctr_f["contratos_de_servicio"]["relacion_id"]: "rel1"})
    assert buscar.call_args.args[1][f"answers.{fx['estado']}"] == {"$in": [_opt("Aceptada"), _opt("Suspendida")]}
    cuenta.sync_conexion("rel1", "Contratista")
    assert buscar.call_args.args[1][f"answers.{fx['estado']}"] == {"$in": [_opt("Aceptada")]}


def ligar_con_error(cuenta, mocker, se_guardo):
    """
    El cliente recibe gente nueva y algo truena al guardar el contrato. Si se
    alcanzó a guardar, lo que falló fue el cálculo: se deja en la cola. Si no,
    el error regresa para que el contratista lo repita.
    """
    fc, fr = cuenta.ctr_f["contratos_de_servicio"], cuenta.ctr_f["relaciones_entre_empresas"]
    cuenta.CONTRATOS_FORM, cuenta.RELACIONES_FORM = 3, 2
    contrato = {"_id": "c1", "answers": {fc["relacion_id"]: "rel1", fc["empleados"]: [{"viejo": 1}]}}
    rel = {"_id": "rel1", "answers": {fr["contratista_id"]: "ctr1", fr["cliente_id"]: "cli1"}}
    mocker.patch.object(cuenta, "_ctr_get", side_effect=lambda form, rid: rel if form == 2 else contrato)
    mocker.patch.object(cuenta, "sync_yo_remoto")

    def guardar(rec, cambios, accion):
        if se_guardo:
            contrato["answers"] = {**contrato["answers"], **cambios}
        raise Exception("LinkaForm no respondió")

    mocker.patch.object(cuenta, "_ctr_guardar_cambio", side_effect=guardar)
    fondo = mocker.patch.object(cuenta, "_sync_en_fondo")
    return fondo, lambda: cuenta._sync_in_personal(cuenta, "rel1", {"contrato_id": "c1", "empleados": [], "activos": []})


@pytest.mark.unit
@pytest.mark.target("_sync_in_personal")
def test_si_falla_el_calculo_al_ligar_se_recalcula_despues(cuenta, mocker):
    """Antes el porcentaje quedaba mal hasta la corrida diaria."""
    fondo, recibir = ligar_con_error(cuenta, mocker, se_guardo=True)
    out = recibir()
    assert out["lote"] is True and out["activos"] == []
    fondo.assert_called_once_with((cuenta.sync_recalcular, ("ctr1", "cli1"), {}))


@pytest.mark.unit
@pytest.mark.target("_sync_in_personal")
def test_si_no_se_guardo_el_contrato_el_error_regresa(cuenta, mocker):
    """El contratista tiene que saberlo para volver a mandarlo."""
    fondo, recibir = ligar_con_error(cuenta, mocker, se_guardo=False)
    with pytest.raises(Exception, match="no respondió"):
        recibir()
    fondo.assert_not_called()
