# coding: utf-8

"""Contratistas: activos reales con los que el contratista cubre un contrato.

Back: contratistas_contrato_activos.py (ligar_activos_contrato, copia en el
renglón), contratistas_cumplimiento.py (una fila por activo), contratistas_sync.py
(renglones que llegan a la cuenta del cliente) y contratistas_acceso.py (caseta).
Se corren a mano (no están en test_unit_cases.py).
"""

import pytest

from ..data.contratistas_data import CLIENTE, CONTRATISTA, REQ_VIGENCIA, REQUERIMIENTO_ID
from .test_unit_cases import hoy_fijo, mensaje

pytestmark = pytest.mark.back("sanic")

CONTRATO_ID = "6900000000000000000000d9"
GRUA, TALADRO = "tipo-grua", "tipo-taladro"
GRUA_1, GRUA_2, TALADRO_1 = "activo-grua-1", "activo-grua-2", "activo-taladro-1"
FOTO = "https://archivos.test/grua.jpg"


def opt(valor):
    from lkf_addons.accesos.contratistas_contratos import opt as _opt
    return _opt(valor)


def renglon(acc, activo_id, tipo_id, nombre="Activo", alta="2026-03-01", **otros):
    f = acc.ctr_f["contratos_de_servicio"]
    return {f["activo_id"]: activo_id, f["activo"]: nombre, f["activo_equipo_id"]: tipo_id,
            f["activo_fecha_alta"]: alta, **{f[k]: v for k, v in otros.items()}}


def contrato(acc, activos=(), fin="2026-12-31"):
    """Contrato que pide una grúa (Vehículo) y un taladro (Herramienta)."""
    f = acc.ctr_f["contratos_de_servicio"]
    return {"_id": CONTRATO_ID, "answers": {
        f["folio"]: "C-0001", f["inicio"]: "2026-01-01", f["fin"]: fin,
        f["relacion_id"]: "relacion", f["cliente_id"]: CLIENTE,
        f["contratista_id"]: CONTRATISTA, f["contratista"]: "Contratista",
        f["equipos"]: [
            {f["equipo_id"]: GRUA, f["equipo"]: "Grúa", f["equipo_clase"]: opt("Vehículo"), f["equipo_cantidad"]: 2},
            {f["equipo_id"]: TALADRO, f["equipo"]: "Taladro", f["equipo_clase"]: opt("Herramienta"), f["equipo_cantidad"]: 1}],
        f["activos"]: list(activos)}}


def activo(activo_id, clase, nombre, estado="Activo"):
    return {"id": activo_id, "nombre": nombre, "clase": clase, "estado": estado, "marca": "Marca", "modelo": "M1",
            "foto": {"name": "grua.jpg", "file_url": FOTO}}


@pytest.fixture
def contratista(accesos_no_api, mocker):
    """Mi empresa es la contratista del contrato y tiene dos grúas y un taladro.
    `acc.guardados` son los renglones de activos que se guardaron."""
    acc = accesos_no_api
    hoy_fijo(acc, mocker)  # 2026-06-15
    f = acc.ctr_f["contratos_de_servicio"]
    acc.mis_activos = {
        GRUA_1: activo(GRUA_1, "Vehículo", "Grúa 1"), GRUA_2: activo(GRUA_2, "Vehículo", "Grúa 2"),
        TALADRO_1: activo(TALADRO_1, "Herramienta", "Taladro 1")}
    acc.guardados = None
    mocker.patch.object(acc, "CONTRATOS_FORM", 9001, create=True)
    mocker.patch.object(acc, "ctr_empresa_activa_id", return_value=CONTRATISTA)
    mocker.patch.object(type(acc), "ACTIVOS_FORM", new_callable=mocker.PropertyMock, return_value=9004)
    mocker.patch.object(acc, "_ctr_get", side_effect=lambda _form, i: {"_id": i, "answers": {}})
    mocker.patch.object(acc, "_act_get", side_effect=lambda i: {"_id": i, "answers": {}})
    mocker.patch.object(acc, "act_out", side_effect=lambda rec: acc.mis_activos[rec["_id"]])
    mocker.patch.object(acc, "_sync_en_fondo")

    def guardar(_rec, nuevos, *_a, **_k):
        acc.guardados = nuevos[f["activos"]]
        return {"id": CONTRATO_ID}

    mocker.patch.object(acc, "_ctr_guardar_cambio", side_effect=guardar)
    acc.con_contrato = lambda *activos, **k: mocker.patch.object(
        acc, "_ctr_contrato_visible", return_value=contrato(acc, activos, **k))
    return acc


def ligados(acc):
    f = acc.ctr_f["contratos_de_servicio"]
    return {(g[f["activo_id"]], g[f["activo_equipo_id"]], g[f["activo_fecha_alta"]]) for g in acc.guardados}


@pytest.mark.unit
@pytest.mark.target("ligar_activos_contrato")
def test_ligar_deja_solo_los_elegidos_de_ese_tipo_y_conserva_su_fecha_de_alta(contratista):
    """La grúa 1 ya estaba desde marzo: conserva su fecha. La grúa 2 entra hoy y el
    taladro, de otro tipo, no se toca. Si falla, cambiar un tipo borra otro o
    reinicia los plazos de los documentos."""
    acc = contratista
    acc.con_contrato(renglon(acc, GRUA_1, GRUA), renglon(acc, TALADRO_1, TALADRO))

    acc.ligar_activos_contrato(CONTRATO_ID, GRUA, [GRUA_1, GRUA_2, GRUA_2])

    assert ligados(acc) == {(GRUA_1, GRUA, "2026-03-01"), (GRUA_2, GRUA, "2026-06-15"),
                            (TALADRO_1, TALADRO, "2026-03-01")}
    acc._sync_en_fondo.assert_called_once()


@pytest.mark.unit
@pytest.mark.target("ligar_activos_contrato")
def test_el_renglon_lleva_nombre_y_foto_del_activo(contratista):
    """El cliente no tiene el registro del activo: lo ve con la copia del renglón."""
    acc = contratista
    f = acc.ctr_f["contratos_de_servicio"]
    acc.con_contrato()

    acc.ligar_activos_contrato(CONTRATO_ID, GRUA, [GRUA_1])

    (g,) = acc.guardados
    assert (g[f["activo"]], g[f["activo_equipo"]], g[f["activo_foto_url"]]) == ("Grúa 1", "Grúa", FOTO)


@pytest.mark.unit
@pytest.mark.target("ligar_activos_contrato")
def test_quitar_todos_los_activos_de_un_tipo(contratista):
    acc = contratista
    acc.con_contrato(renglon(acc, GRUA_1, GRUA), renglon(acc, TALADRO_1, TALADRO))

    acc.ligar_activos_contrato(CONTRATO_ID, GRUA, [])

    assert ligados(acc) == {(TALADRO_1, TALADRO, "2026-03-01")}


def no_se_liga(acc, tipo_id, ids, dice):
    """`dice`: palabras del aviso, para que otro error no cuente como la regla."""
    with pytest.raises(Exception) as exc:  # LKFException, armada por la instancia
        acc.ligar_activos_contrato(CONTRATO_ID, tipo_id, ids)
    assert dice in mensaje(exc)
    assert acc.guardados is None


@pytest.mark.unit
@pytest.mark.target("ligar_activos_contrato")
def test_no_se_liga_un_activo_de_otra_clase(contratista):
    """El contrato pide una grúa (Vehículo): un taladro no la cubre."""
    contratista.con_contrato()
    no_se_liga(contratista, GRUA, [TALADRO_1], "pide Vehículo")


@pytest.mark.unit
@pytest.mark.target("ligar_activos_contrato")
def test_no_se_liga_un_activo_inactivo(contratista):
    contratista.con_contrato()
    contratista.mis_activos[GRUA_2]["estado"] = "Inactivo"
    no_se_liga(contratista, GRUA, [GRUA_2], "inactivo")


@pytest.mark.unit
@pytest.mark.target("ligar_activos_contrato")
def test_no_se_liga_a_un_tipo_que_el_contrato_no_pide(contratista):
    contratista.con_contrato()
    no_se_liga(contratista, "tipo-ajeno", [GRUA_1], "no pide ese tipo")


@pytest.mark.unit
@pytest.mark.target("ligar_activos_contrato")
def test_no_se_liga_a_un_contrato_vencido(contratista):
    contratista.con_contrato(fin="2026-05-31")
    no_se_liga(contratista, GRUA, [GRUA_1], "vigentes")


@pytest.mark.unit
@pytest.mark.target("ligar_activos_contrato")
def test_el_cliente_no_liga_activos(contratista, mocker):
    """Solo el contratista dice con qué activos cubre el contrato."""
    contratista.con_contrato()
    mocker.patch.object(contratista, "ctr_empresa_activa_id", return_value=CLIENTE)
    no_se_liga(contratista, GRUA, [GRUA_1], "Solo la empresa contratista")


@pytest.mark.unit
@pytest.mark.target("delete_activo")
def test_no_se_elimina_un_activo_ligado_a_un_contrato_vigente(contratista, mocker):
    """Si falla, el contrato se queda con un activo que ya no existe."""
    acc = contratista
    mocker.patch.object(acc, "_ctr_find", return_value=[contrato(acc, [renglon(acc, GRUA_1, GRUA)])])
    borrar = mocker.patch.object(acc, "lkf_api")

    with pytest.raises(Exception) as exc:
        acc.delete_activo(GRUA_1)
    assert "ligado a contratos" in mensaje(exc)

    borrar.patch_record_list.assert_not_called()


def filas_de_activos(acc, activos):
    req = {"nombre": "Póliza", "ambito": "Equipo", "limitante": True, **REQ_VIGENCIA, "id": REQUERIMIENTO_ID}
    cache = {f"rec:{GRUA}": [REQUERIMIENTO_ID], f"rec:{TALADRO}": [REQUERIMIENTO_ID], f"req:{REQUERIMIENTO_ID}": req}
    return [(x["sujeto"]["equipo"]["id"], x["periodo"]["inicio"])
            for x in acc._cum_filas_contrato(contrato(acc, activos), cache)]


@pytest.mark.unit
@pytest.mark.target("_cum_filas_contrato")
def test_cada_activo_ligado_tiene_sus_requerimientos(accesos_no_api, mocker):
    """Dos grúas piden dos pólizas. El taladro, sin activo ligado, se sigue pidiendo
    por su tipo para que el contrato no salga completo sin tenerlo."""
    acc = accesos_no_api
    hoy_fijo(acc, mocker)

    filas = filas_de_activos(acc, [renglon(acc, GRUA_1, GRUA), renglon(acc, GRUA_2, GRUA)])

    assert sorted(i for i, _ in filas) == [GRUA_1, GRUA_2, TALADRO]


@pytest.mark.unit
@pytest.mark.target("_sync_activos_in")
def test_la_cuenta_del_cliente_rehace_los_renglones_que_llegan(accesos_no_api):
    """De la otra cuenta solo cuentan los datos que se muestran: el nombre del tipo
    es el del contrato, una fecha futura se cambia por hoy y una foto que no es
    https no entra."""
    acc = accesos_no_api
    f = acc.ctr_f["contratos_de_servicio"]
    llega = [renglon(acc, GRUA_1, GRUA, "Grúa 1", activo_equipo="Otro nombre", activo_foto_url=FOTO),
             renglon(acc, GRUA_2, GRUA, "Grúa 2", alta="2030-01-01", activo_foto_url="javascript:alert(1)")]

    uno, dos = acc._sync_activos_in(acc, contrato(acc)["answers"], llega, "2026-06-15")

    assert (uno[f["activo_equipo"]], uno[f["activo_foto_url"]], uno[f["activo_fecha_alta"]]) == ("Grúa", FOTO, "2026-03-01")
    assert f["activo_foto_url"] not in dos and dos[f["activo_fecha_alta"]] == "2026-06-15"


@pytest.mark.unit
@pytest.mark.target("_sync_activos_in")
def test_la_cuenta_del_cliente_omite_un_tipo_que_ya_no_pide(accesos_no_api):
    """Los activos llegan junto con el personal: si el cliente quitó un tipo, ese
    activo se omite. Si truena, los empleados del contrato tampoco llegan."""
    acc = accesos_no_api
    f = acc.ctr_f["contratos_de_servicio"]

    out = acc._sync_activos_in(acc, contrato(acc)["answers"],
                               [renglon(acc, GRUA_1, "tipo-ajeno"), renglon(acc, GRUA_2, GRUA)], "2026-06-15")

    assert [g[f["activo_id"]] for g in out] == [GRUA_2]


@pytest.mark.unit
@pytest.mark.target("ligar_activos_contrato")
def test_un_activo_cuyo_tipo_salio_del_contrato_queda_libre(contratista):
    """El cliente cambió "Grúa vieja" por "Grúa": el activo se puede ligar al nuevo
    y el renglón huérfano desaparece."""
    acc = contratista
    acc.con_contrato(renglon(acc, GRUA_1, "tipo-que-ya-no-esta"))

    acc.ligar_activos_contrato(CONTRATO_ID, GRUA, [GRUA_1])

    assert [(i, t) for i, t, _ in ligados(acc)] == [(GRUA_1, GRUA)]


@pytest.mark.unit
@pytest.mark.target("ligar_activos_contrato")
def test_un_activo_que_ya_no_existe_sale_del_contrato(contratista, mocker):
    acc = contratista
    acc.con_contrato(renglon(acc, GRUA_1, GRUA))
    mocker.patch.object(acc, "_ctr_get", side_effect=lambda _form, i: None if i == GRUA_1 else {"_id": i})

    acc.ligar_activos_contrato(CONTRATO_ID, GRUA, [GRUA_1, GRUA_2])

    assert [i for i, _, _ in ligados(acc)] == [GRUA_2]


@pytest.mark.unit
@pytest.mark.target("_cact_refrescar")
def test_cambiar_la_foto_del_activo_actualiza_su_contrato_y_se_manda(contratista, mocker):
    """El cliente solo ve la copia del renglón: si no se refresca, se queda con la
    foto o el nombre viejos."""
    acc = contratista
    f = acc.ctr_f["contratos_de_servicio"]
    mocker.patch.object(acc, "_ctr_find", return_value=[
        contrato(acc, [renglon(acc, GRUA_1, GRUA, "Nombre viejo"), renglon(acc, TALADRO_1, TALADRO)])])

    acc._cact_refrescar(GRUA_1)

    por_id = {g[f["activo_id"]]: g for g in acc.guardados}
    assert (por_id[GRUA_1][f["activo"]], por_id[GRUA_1][f["activo_foto_url"]]) == ("Grúa 1", FOTO)
    assert por_id[GRUA_1][f["activo_fecha_alta"]] == "2026-03-01" and TALADRO_1 in por_id
    acc._sync_en_fondo.assert_called_once()


@pytest.mark.unit
@pytest.mark.target("_acc_activos")
def test_la_caseta_ve_los_activos_y_lo_que_les_falta(accesos_no_api, mocker):
    """El guardia ve la foto del activo y qué documento le falta. Es informativo:
    no se usa para decidir la entrada de la persona."""
    acc = accesos_no_api
    fcu = acc.ctr_f["cumplimiento_de_requerimientos"]
    mocker.patch.object(acc, "CUMPLIMIENTO_FORM", 9002, create=True)
    mocker.patch.object(acc, "_ctr_find", return_value=[
        {"answers": {fcu["sujeto_equipo_id"]: GRUA_1, fcu["requerimiento"]: "Póliza", fcu["estado"]: opt("Vencido")}},
        {"answers": {fcu["sujeto_equipo_id"]: GRUA_1, fcu["requerimiento"]: "Factura", fcu["estado"]: opt("Cumplido")}}])

    out = acc._acc_activos(contrato(acc, [renglon(acc, GRUA_1, GRUA, "Grúa 1", activo_foto_url=FOTO)]))

    (g,) = out[GRUA]
    assert (g["nombre"], g["foto_url"], g["pendientes"]) == ("Grúa 1", FOTO, ["Póliza"])
