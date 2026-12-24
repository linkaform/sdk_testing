# coding: utf-8

"""Contratistas: el proceso diario (2612-1865) que recalcula vencidos y %.

Un solo cron por cuenta corre TAREAS_DIARIAS; hoy solo está contratistas. Se
corren a mano (no están en test_unit_cases.py).
"""

import asyncio
import json
import threading
import time
from datetime import date

import pytest

from ..data.contratistas_data import REQUERIMIENTO_ID
from .test_unit_cambio_anio import CONTRATO_ID, Forma, con_docs, contrato, documento

pytestmark = pytest.mark.back("sanic")

PROPIA = "6900000000000000000000b1"
OTRO_CONTRATO = "6900000000000000000000d2"


def cuenta_con_contratistas(acc, mocker):
    acc.CUMPLIMIENTO_FORM = acc.EMPRESAS_FORM = acc.CONTRATOS_FORM = 1
    mocker.patch.object(acc, "ctr_empresa_propia", return_value={"_id": PROPIA})


@pytest.mark.unit
@pytest.mark.target("correr_tareas_diarias", "diaria_contratistas")
def test_un_documento_que_vence_hoy_sale_vencido_manana(accesos_no_api, mocker):
    """
    Lo que pide la tarea: el documento vence el 22, nadie toca nada, y la
    corrida del 23 deja el requerimiento Vencido y baja el % del contrato. Si
    falla, el contrato sigue Activo con un documento vencido.
    """
    from lkf_addons.accesos.contratistas_contratos import opt

    acc = accesos_no_api
    f, fc, fcu = (acc.ctr_f[k] for k in
                  ("documentos_de_cumplimiento", "contratos_de_servicio", "cumplimiento_de_requerimientos"))
    unico = documento(acc, None, vigencia_fin="2026-12-22")
    unico["answers"][f["requerimiento_id"]] = REQUERIMIENTO_ID
    docs = [unico, documento(acc, "2026-12")]
    forma = Forma(acc, mocker)
    cuenta_con_contratistas(acc, mocker)
    acc.CUMPLIMIENTO_FORM, acc.CONTRATOS_FORM, acc.EMPRESAS_FORM = 1, 2, 4
    rec = contrato(acc, "2026-12-01", "2027-12-31")
    forma.buscar(rec)
    mocker.patch.object(acc, "_ctr_get", return_value=rec)
    mocker.patch.object(acc, "_cum_relaciones_visibles", return_value=["relacion"])
    mocker.patch.object(acc, "sync_es_espejo", return_value=False)
    mocker.patch.object(acc, "sync_cumplimiento_seguro", return_value=None)
    mocker.patch.object(acc, "_ctr_evento")
    mocker.patch.object(acc, "recalcular_relacion", return_value={"relacion": "relacion"})
    mocker.patch.object(acc, "_ctr_patch",
                        side_effect=lambda form, rid, answers, accion: rec.update(answers=answers))
    real = acc.recalcular_contrato
    mocker.patch.object(acc, "recalcular_contrato", side_effect=lambda rid, _cache: real(rid, con_docs(docs)))

    assert acc.correr_tareas_diarias()["contratistas"]["contratos"] == 1
    assert forma.fila("unico")[fcu["estado"]] == opt("Cumplido"), "El día que vence todavía cubre"
    assert rec["answers"][fc["cumplimiento_pct"]] == 100
    assert rec["answers"][fc["estatus"]] == opt("Activo")

    forma.hoy(date(2026, 12, 23))
    acc.correr_tareas_diarias()

    assert forma.fila("unico")[fcu["estado"]] == opt("Vencido")
    assert rec["answers"][fc["cumplimiento_pct"]] == 50
    assert rec["answers"][fc["estatus"]] == opt("En documentación")


def dos_contratos(acc, mocker):
    """Una relación con dos contratos; el primero truena."""
    cuenta_con_contratistas(acc, mocker)
    mocker.patch.object(acc, "_cum_relaciones_visibles", return_value=["relacion"])
    mocker.patch.object(acc, "_rel_visible")
    mocker.patch.object(acc, "ctr_empresa_activa_id", return_value=PROPIA)
    mocker.patch.object(acc, "_ctr_find", return_value=[{"_id": CONTRATO_ID}, {"_id": OTRO_CONTRATO}])
    mocker.patch.object(acc, "recalcular_relacion",
                        side_effect=lambda *a, **k: {"relacion": "relacion", "actualizadas": 2})

    def recalcular(rid, _cache):
        if rid == CONTRATO_ID:
            raise Exception("LinkaForm no respondió")
        return {"contrato": rid, "actualizadas": 3, "sin_guardar": 1, "sync": {"error": "la otra cuenta no respondió"}}
    return mocker.patch.object(acc, "recalcular_contrato", side_effect=recalcular)


@pytest.mark.unit
@pytest.mark.target("recalcular_cumplimiento", "diaria_contratistas")
def test_un_contrato_con_error_no_frena_a_los_demas(accesos_no_api, mocker):
    """
    Antes, el primer contrato que fallaba detenía el recálculo y los siguientes
    se quedaban viejos sin que nadie lo supiera. Ahora siguen y el resumen dice
    cuál falló y cuál no llegó a la otra cuenta.
    """
    acc = accesos_no_api
    dos_contratos(acc, mocker)

    assert acc.diaria_contratistas() == {
        "contratos": 1, "espejo": 0, "relaciones": 1,
        "creadas": 0, "actualizadas": 5, "borradas": 0, "sin_guardar": {OTRO_CONTRATO: 1},
        "errores": [{"contrato": CONTRATO_ID, "error": "LinkaForm no respondió"}],
        "sync_fallidas": [OTRO_CONTRATO]}


@pytest.mark.unit
@pytest.mark.target("recalcular_cumplimiento")
def test_las_filas_de_la_relacion_van_antes_que_sus_contratos(accesos_no_api, mocker):
    """
    Un documento limitante asignado a la relación también decide el estatus de
    sus contratos. Si sus filas se actualizan después, el contrato amanece
    Activo y se corrige hasta la noche siguiente.
    """
    acc = accesos_no_api
    orden = []
    mocker.patch.object(acc, "_ctr_find", return_value=[{"_id": CONTRATO_ID}])
    mocker.patch.object(acc, "_cum_relaciones_visibles", return_value=["relacion"])
    mocker.patch.object(acc, "recalcular_contrato", side_effect=lambda *a: orden.append("contrato"))
    mocker.patch.object(acc, "recalcular_relacion", side_effect=lambda rid, _cache, solo_filas=False:
                        orden.append("filas" if solo_filas else "porcentaje"))

    acc.recalcular_cumplimiento(empresa_id=PROPIA)

    assert orden == ["filas", "contrato", "porcentaje"]


def sin_guardar_si_linkaform_responde(acc, mocker, status, guardo):
    """
    linkaform_api no lanza si LinkaForm rechaza el PATCH. Si falla, un permiso
    malo del usuario del cron deja todo sin vencer y el log dice que salió bien.
    Regresa cuántas filas se reportan sin guardar cuando el PATCH contesta
    `status`; `guardo`: si de todos modos quedó guardado.
    """
    f = acc.ctr_f["documentos_de_cumplimiento"]
    unico = documento(acc, None, vigencia_fin="2026-12-22")
    unico["answers"][f["requerimiento_id"]] = REQUERIMIENTO_ID
    docs = [unico, documento(acc, "2026-12")]
    forma = Forma(acc, mocker)
    rec = contrato(acc, "2026-12-01", "2026-12-31")
    forma.recalcular(rec, con_docs(docs))
    # Ids de Mongo de verdad: la revisión los convierte a ObjectId.
    forma.rows = {f"{n:024x}": {**r, "_id": f"{n:024x}"} for n, r in enumerate(forma.rows.values(), 1)}
    forma.hoy(date(2026, 12, 23))
    mocker.patch.object(acc, "_ctr_find", side_effect=lambda form, match=None, **k: [
        forma.rows[str(i)] for i in (match or {}).get("_id", {}).get("$in", [])])

    def responde(answers, form, record_id):
        if guardo:
            forma.cambiar(answers, form, record_id)
        return {"status_code": status}
    acc.lkf_api.patch_multi_record.side_effect = responde

    res = forma.recalcular(rec, con_docs(docs))
    assert res["actualizadas"] == 1
    return res.get("sin_guardar")


@pytest.mark.unit
@pytest.mark.target("_cum_sincronizar", "_cum_sin_guardar")
def test_una_escritura_rechazada_se_reporta(accesos_no_api, mocker):
    """El usuario del cron no tiene permiso (401)."""
    assert sin_guardar_si_linkaform_responde(accesos_no_api, mocker, 401, guardo=False) == 1


@pytest.mark.unit
@pytest.mark.target("_cum_sincronizar", "_cum_sin_guardar")
def test_un_502_que_si_se_guardo_no_se_reporta(accesos_no_api, mocker):
    """linkaform_api lo reintenta por dentro."""
    assert sin_guardar_si_linkaform_responde(accesos_no_api, mocker, 502, guardo=True) is None


@pytest.mark.unit
@pytest.mark.target("_cum_sin_guardar")
def test_un_borrado_rechazado_tambien_se_reporta(accesos_no_api, mocker):
    """Las filas que ya no aplican se borran; si LinkaForm lo rechaza, siguen contando en el %."""
    acc = accesos_no_api
    forma = Forma(acc, mocker)
    forma.recalcular(contrato(acc, "2026-12-01", "2026-12-31"), con_docs())
    forma.rows = {f"{n:024x}": {**r, "_id": f"{n:024x}"} for n, r in enumerate(forma.rows.values(), 1)}
    mocker.patch.object(acc, "_ctr_find", side_effect=lambda form, match=None, **k: [
        forma.rows[str(i)] for i in match["_id"]["$in"]])
    acc.lkf_api.patch_record_list.side_effect = lambda _data: [(0, {"status_code": 403})]

    res = acc._cum_sincronizar([], list(forma.rows.values()), PROPIA, {})
    assert res["borradas"] == res["sin_guardar"] == len(forma.rows) > 0


@pytest.mark.unit
@pytest.mark.target("recalcular_cumplimiento")
def test_una_relacion_ilegible_no_frena_a_las_demas(accesos_no_api, mocker):
    """Si Mongo falla al buscar los contratos de una relación, las otras sí se recalculan ese día."""
    acc = accesos_no_api
    mocker.patch.object(acc, "_cum_relaciones_visibles", return_value=["mala", "buena"])
    mocker.patch.object(acc, "recalcular_relacion", side_effect=lambda rid, *a, **k: {"relacion": rid})
    mocker.patch.object(acc, "_ctr_find", side_effect=[Exception("Mongo no respondió"), []])

    assert acc.recalcular_cumplimiento(empresa_id=PROPIA) == [
        {"relacion": "mala", "error": "Mongo no respondió"},
        {"relacion": "buena", "creadas": 0, "actualizadas": 0, "borradas": 0}]


@pytest.mark.unit
@pytest.mark.target("recalcular_cumplimiento")
def test_recalcular_una_relacion_a_mano_si_avisa_el_error(accesos_no_api, mocker):
    """
    Quien pide una relación espera la respuesta: ahí el error se lanza. Si
    falla, soporte ve un recálculo correcto que no lo fue.
    """
    acc = accesos_no_api
    dos_contratos(acc, mocker)

    with pytest.raises(Exception, match="LinkaForm no respondió"):
        acc.recalcular_cumplimiento(relacion_id="relacion")


@pytest.mark.unit
@pytest.mark.target("diaria_contratistas")
def test_usa_la_empresa_propia_y_no_la_del_usuario_del_cron(accesos_no_api, mocker):
    """
    El usuario del cron puede estar ligado como empleado a otra empresa. Si
    falla, se recalculan las relaciones de esa empresa y no las de la cuenta.
    """
    acc = accesos_no_api
    cuenta_con_contratistas(acc, mocker)
    activa = mocker.patch.object(acc, "ctr_empresa_activa_id", return_value="otra")
    visibles = mocker.patch.object(acc, "_cum_relaciones_visibles", return_value=[])

    acc.diaria_contratistas()

    visibles.assert_called_once_with(PROPIA)
    activa.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("correr_tareas_diarias")
def test_una_tarea_que_falla_no_frena_a_la_siguiente(accesos_no_api, mocker):
    """El cron es uno solo para todo: una tarea con error no puede dejar sin correr a las demás."""
    acc = accesos_no_api
    acc.TAREAS_DIARIAS = (("rota", "tarea_rota"), ("buena", "tarea_buena"))
    acc.tarea_rota = mocker.Mock(side_effect=Exception("tronó"))
    acc.tarea_buena = mocker.Mock(return_value={"hechas": 3})

    assert acc.correr_tareas_diarias() == {"rota": {"error": "tronó"}, "buena": {"hechas": 3}}


@pytest.mark.unit
@pytest.mark.target("diaria_contratistas")
def test_la_diaria_se_omite_sin_la_forma_de_cumplimiento(accesos_no_api, mocker):
    """El mismo script sirve en cuentas que no usan contratistas: no es un error."""
    acc = accesos_no_api
    cuenta_con_contratistas(acc, mocker)
    acc.CUMPLIMIENTO_FORM = None
    recalcular = mocker.patch.object(acc, "recalcular_cumplimiento")

    assert "omitida" in acc.diaria_contratistas()
    recalcular.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("diaria_contratistas")
def test_la_diaria_se_omite_sin_empresa_propia(accesos_no_api, mocker):
    """Tiene las formas, pero nadie ha dado de alta la empresa de la cuenta."""
    acc = accesos_no_api
    cuenta_con_contratistas(acc, mocker)
    mocker.patch.object(acc, "ctr_empresa_propia", return_value=None)
    recalcular = mocker.patch.object(acc, "recalcular_cumplimiento")

    assert "omitida" in acc.diaria_contratistas()
    recalcular.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("post_tareas_diarias", "post_recalcular_cumplimiento")
def test_la_ruta_responde_sin_esperar_y_no_encima_corridas(accesos_no_api, mocker):
    """
    Una corrida pasa del límite de 60 s de Sanic: se responde 202 y sigue atrás.
    Mientras corre no entra otra igual, y si una truena la siguiente sí puede
    entrar. El recálculo manual no espera a las demás tareas diarias. Si falla,
    un error deja la cuenta sin proceso diario hasta reiniciar Sanic.
    """
    from lkf_addons.accesos import routes

    seguir, corridas = threading.Event(), []

    def diarias():
        corridas.append("diarias")
        seguir.wait(5)

    def recalculo():
        corridas.append("recalculo")
        raise Exception("tronó")

    mocker.patch.object(routes.service, "correr_tareas_diarias", diarias)
    mocker.patch.object(routes.service, "recalcular_cumplimiento", recalculo)
    mocker.patch.object(routes, "_ocr_payload", return_value={})

    async def pedir():
        primera = await routes.post_tareas_diarias(None)
        encimada = await routes.post_tareas_diarias(None)
        con_error = await routes.post_recalcular_cumplimiento(None)
        limite = time.monotonic() + 2
        while routes.service.RECALCULO.locked():
            if time.monotonic() > limite:
                # RECALCULO es de la clase: si queda tomado, también falla lo que sigue.
                seguir.set()
                routes.service.RECALCULO.release()
                pytest.fail("el candado se quedó tomado tras el error")
            await asyncio.sleep(0.01)
        otra_vez = await routes.post_recalcular_cumplimiento(None)
        seguir.set()
        await asyncio.gather(*routes._en_fondo)
        despues = await routes.post_tareas_diarias(None)
        await asyncio.gather(*routes._en_fondo)
        return primera, encimada, con_error, otra_vez, despues

    res = asyncio.run(pedir())
    assert [r.status for r in res] == [202] * 5
    assert [json.loads(r.body)["data"]["ya_corria"] for r in res] == [False, True, False, False, False]
    assert corridas == ["diarias", "recalculo", "recalculo", "diarias"]
