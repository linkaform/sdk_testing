# coding: utf-8

"""Contratistas: el proceso diario manda lo que no llegó a la otra cuenta.

El cliente dice qué documentos tiene (sync_cuadrar_documentos) y el contratista
le manda lo que falta (_sync_in_cuadrar_documentos). Se corren a mano (no están
en test_unit_cases.py).
"""

import pytest

pytestmark = pytest.mark.back("sanic")

SYNC = "lkf_addons.accesos.contratistas_sync"
CLI, CTR, REL = "cli1", "ctr1", "rel1"
D1 = "6900000000000000000000a1"
D2 = "6900000000000000000000a2"


def opt(valor):
    from lkf_addons.accesos.contratistas_contratos import opt as _opt
    return _opt(valor)


def comentario(acc, texto):
    f = acc.ctr_f["documentos_de_cumplimiento"]
    return {f["comentario_autor"]: "ana", f["comentario_fecha"]: "2026-12-22 10:00:00", f["comentario_texto"]: texto}


def documento(acc, rid=D1, versiones=1, decision="Pendiente", fecha="", textos=(), empleado=None):
    f = acc.ctr_f["documentos_de_cumplimiento"]
    return {"_id": rid, "answers": {
        f["dueno_tipo"]: opt("Persona" if empleado else "Empresa"), f["dueno_empleado_id"]: empleado,
        f["dueno_empresa_id"]: CTR, f["compartido_con"]: [{f["compartido_con_id"]: CLI}],
        f["versiones"]: [{f["version_numero"]: n + 1} for n in range(versiones)],
        f["comentarios"]: [comentario(acc, t) for t in textos],
        f["aprobaciones"]: [{f["aprobacion_cliente_id"]: CLI, f["aprobacion_decision"]: opt(decision),
                             f["aprobacion_fecha"]: fecha}]}}


def huellas(acc, *textos):
    from lkf_addons.accesos.contratistas_sync import _huellas_comentarios
    return _huellas_comentarios(acc.ctr_f["documentos_de_cumplimiento"], [comentario(acc, t) for t in textos])


def alla(acc, rid=D1, versiones=1, decision="Pendiente", fecha="", textos=()):
    return {"id": rid, "versiones": versiones, "decision": decision, "fecha": fecha,
            "comentarios": huellas(acc, *textos)}


@pytest.fixture
def cuenta(accesos_no_api, mocker):
    """La cuenta con una relación, un contrato con el empleado emp1 y sus documentos."""
    acc = accesos_no_api
    acc.DOCUMENTOS_FORM, acc.RELACIONES_FORM, acc.CONTRATOS_FORM, acc.CONEXIONES_FORM = 1, 2, 3, 4
    fr, fc, fx = (acc.ctr_f[k] for k in
                  ("relaciones_entre_empresas", "contratos_de_servicio", "conexiones_entre_cuentas"))
    acc.docs = []
    con = {"_id": "con1", "answers": {fx["relacion_id"]: REL}}
    filas = {2: [{"_id": REL, "answers": {fr["cliente_id"]: CLI, fr["contratista_id"]: CTR}}],
             3: [{"_id": "c1", "answers": {fc["empleados"]: [{fc["empleado_id"]: "emp1"}]}}], 4: [con]}
    f = acc.ctr_f["documentos_de_cumplimiento"]

    def compartidos(match):
        cliente = (match or {}).get(f"answers.{f['compartido_con']}.{f['compartido_con_id']}")
        return [d for d in acc.docs if d["answers"][f["dueno_empresa_id"]] == match[f"answers.{f['dueno_empresa_id']}"]
                and (not cliente or cliente in [c[f["compartido_con_id"]] for c in d["answers"][f["compartido_con"]]])]

    mocker.patch.object(acc, "_ctr_find", side_effect=lambda form, match=None, **k:
                        compartidos(match) if form == 1 else filas[form])
    mocker.patch.object(acc, "cr", mocker.Mock(**{"find.return_value": []}))
    mocker.patch(f"{SYNC}.time")  # solo ahí: el sleep global lo usan los hilos de Mongo
    mocker.patch.object(acc, "_ctr_get", side_effect=lambda form, rid: next(
        (r for r in (acc.docs if form == 1 else filas[form]) if r["_id"] == rid), None))
    mocker.patch.object(acc, "sync_conexion", return_value=con)
    mocker.patch.object(acc, "ctr_empresa_propia", return_value={"_id": CTR})
    acc.con = con
    return acc


def comparar(acc, mocker, *tiene, borrados=(), borrados_alla=()):
    """Corre el lado del contratista; regresa (respuesta, enviados, borrados)."""
    # Solo cuenta como borrado si la consulta pide la forma y deleted_at.
    acc.cr.find.side_effect = lambda q, *a: [{"_id": i} for i in borrados] if (
        q.get("form_id") == acc.DOCUMENTOS_FORM and q.get("deleted_at") == {"$exists": True}) else [
        {"_id": i} for i in q["_id"]["$in"]]
    hilo = mocker.patch(f"{SYNC}.threading.Thread")
    res = acc._sync_in_cuadrar_documentos(acc, REL, {"documentos": list(tiene), "borrados": list(borrados_alla)})
    if not hilo.called:
        return res, [], []
    _, enviar, borrar = hilo.call_args.kwargs["args"]
    return res, enviar, borrar


@pytest.mark.unit
@pytest.mark.target("_sync_in_cuadrar_documentos")
@pytest.mark.parametrize("aqui, tiene, enviar, decisiones", [
    ({}, None, [D1], []),
    ({"versiones": 2}, {}, [D1], []),
    ({"versiones": 2}, {"decision": "Aprobado", "fecha": "x"}, [D1], []),
    ({"textos": ["hola"]}, {}, [D1], []),
    ({}, {"textos": ["hola"]}, [], [D1]),
    ({"textos": ["mío"]}, {"textos": ["suyo"]}, [], [D1]),
    ({"textos": ["mío"]}, {"versiones": 2}, [], []),
    ({}, {"decision": "Rechazado", "fecha": "2026-12-22"}, [], [D1]),
    ({"decision": "Aprobado", "fecha": "ayer"}, {"decision": "Aprobado", "fecha": "hoy"}, [], [D1]),
    ({"decision": "Aprobado", "fecha": "hoy", "textos": ["a"]},
     {"decision": "Aprobado", "fecha": "hoy", "textos": ["a"]}, [], []),
    ({"decision": "Aprobado", "fecha": "hoy"}, {}, [], []),
], ids=["falta", "version-atrasada", "decision-de-version-vieja", "le-falta-comentario", "me-falta-comentario",
        "faltan-de-los-dos-primero-lo-suyo", "alla-hay-mas-versiones", "me-falta-decision", "decision-cambiada", "iguales", "pendiente-no-cuenta"])
def test_solo_se_manda_lo_que_falta(cuenta, mocker, aqui, tiene, enviar, decisiones):
    """
    Si falla de menos, un documento que no llegó se queda perdido; si falla de
    más, la corrida diaria reescribe todo en las dos cuentas cada noche.
    """
    cuenta.docs = [documento(cuenta, **aqui)]
    res, van, borrar = comparar(cuenta, mocker, *([] if tiene is None else [alla(cuenta, **tiene)]))

    assert (van, res["decisiones"], borrar) == (enviar, decisiones, [])
    assert res["enviando"] == len(enviar)


@pytest.mark.unit
@pytest.mark.target("_sync_in_cuadrar_documentos", "_sync_sujetos_en_contrato")
def test_no_se_manda_lo_de_un_empleado_fuera_del_contrato(cuenta, mocker):
    """El cliente lo rechaza siempre (409): sin esta regla se intentaría cada noche."""
    cuenta.docs = [documento(cuenta, D1, empleado="emp1"), documento(cuenta, D2, empleado="otro")]
    res, enviar, _ = comparar(cuenta, mocker)

    assert enviar == [D1]
    assert res["sin_contrato"] == 1


@pytest.mark.unit
@pytest.mark.target("_sync_in_cuadrar_documentos")
@pytest.mark.parametrize("borrado, decision, se_borra", [
    (True, "Pendiente", True), (True, "Aprobado", False), (False, "Pendiente", False)])
def test_solo_se_pide_borrar_lo_borrado_y_sin_revisar(cuenta, mocker, borrado, decision, se_borra):
    """Un documento que aquí no aparece por otra razón nunca se borra en el cliente."""
    res, _, borrar = comparar(cuenta, mocker, alla(cuenta, D2, decision=decision), borrados=[D2] if borrado else [])

    assert borrar == ([D2] if se_borra else [])
    assert res["sin_tocar"] == ([] if se_borra else [D2])


@pytest.mark.unit
@pytest.mark.target("_sync_mandar_faltantes", "sync_documento")
def test_un_rechazo_no_frena_a_los_demas_pero_sin_red_se_corta(cuenta, mocker):
    """
    Un documento que el cliente rechaza no puede tapar a los siguientes; si la
    cuenta no responde, seguir tomaría la fila 180 s por documento.
    """
    from lkf_addons.accesos.contratistas_sync import SyncError

    cuenta.docs = [documento(cuenta, D1), documento(cuenta, D2)]
    llamar = mocker.patch.object(cuenta, "sync_llamar", side_effect=[SyncError("no", status=500), {}, {}])
    cuenta._sync_mandar_faltantes(cuenta.con, [D1, D2], ["b1"])
    assert [(c.args[0], c.args[2]["documento_id"], c.args[2]["borrar"]) for c in llamar.call_args_list] == [
        (cuenta.con, D1, False), (cuenta.con, D2, False), (cuenta.con, "b1", True)]

    for caida in (SyncError("sin red", red=True), SyncError("gateway", status=503)):
        llamar = mocker.patch.object(cuenta, "sync_llamar", side_effect=caida)
        cuenta._sync_mandar_faltantes(cuenta.con, [D1, D2], [])
        assert llamar.call_count == 1


@pytest.mark.unit
@pytest.mark.target("_sync_in_cuadrar_documentos")
def test_no_se_manda_lo_de_otro_cliente_ni_lo_que_borraron_alla(cuenta, mocker):
    """Lo borrado en el cliente se rechaza siempre (409); lo de otro cliente no es suyo."""
    f = cuenta.ctr_f["documentos_de_cumplimiento"]
    ajeno = documento(cuenta, D2)
    ajeno["answers"][f["compartido_con"]] = [{f["compartido_con_id"]: "cli2"}]
    cuenta.docs = [documento(cuenta, D1), ajeno]

    res, enviar, _ = comparar(cuenta, mocker, borrados_alla=[D1])
    assert (enviar, res["sin_tocar"]) == ([], [D1])
    assert comparar(cuenta, mocker)[1] == [D1]


@pytest.mark.unit
@pytest.mark.target("sync_recibir")
def test_un_cliente_no_recibe_la_operacion(cuenta, mocker):
    """Solo el dueño de los documentos contesta; al revés, un contratista leería los de otros."""
    fx = cuenta.ctr_f["conexiones_entre_cuentas"]
    cuenta.con["answers"][fx["rol_local"]] = opt("Cliente")
    mocker.patch.object(type(cuenta), "user", {"user_id": 7}, create=True)
    mocker.patch.object(cuenta, "_ctr_find", return_value=cuenta.con)
    mocker.patch.object(cuenta, "sync_yo", return_value=cuenta)

    with pytest.raises(Exception, match="contratista"):
        cuenta.sync_recibir("cuadrar_documentos", {"relacion_id": REL})


@pytest.mark.unit
@pytest.mark.target("_sync_in_documento", "_sync_in_cuadrar_documentos")
def test_la_segunda_corrida_ya_no_manda_nada(cuenta, mocker):
    """
    El cliente guarda lo que se le mandó y se vuelve a comparar con lo que de
    verdad quedó allá. Si falla, las dos cuentas se reescriben cada noche.
    """
    f = cuenta.ctr_f["documentos_de_cumplimiento"]
    mio = documento(cuenta, D1, versiones=2, textos=["hola", "  con espacios "])
    cuenta.docs = [mio]
    assert comparar(cuenta, mocker)[1] == [D1]

    remoto = mocker.Mock()
    mocker.patch.object(cuenta, "sync_yo_remoto", return_value=remoto)
    mocker.patch.object(cuenta, "_sync_puede_escribir", return_value=None)
    mocker.patch.object(cuenta, "_doc_recalcular")
    mocker.patch.object(cuenta, "get_umbral_ia", return_value={"umbral": None})
    cuenta._sync_in_documento(cuenta, REL, {"documento_id": D1, "answers": mio["answers"]})
    quedo = remoto.upsert.call_args.args[2]

    from lkf_addons.accesos.contratistas_sync import _huellas_comentarios
    tiene = {"id": D1, "versiones": len(quedo[f["versiones"]]), "decision": cuenta._sync_decision_de(quedo, CLI)[0],
             "fecha": "", "comentarios": _huellas_comentarios(f, quedo[f["comentarios"]])}
    res, enviar, _ = comparar(cuenta, mocker, tiene)
    assert (enviar, res["decisiones"]) == ([], [])


@pytest.mark.unit
@pytest.mark.target("sync_cuadrar_documentos", "sync_decision_documento")
def test_el_cliente_regresa_solo_las_decisiones_que_le_piden(cuenta, mocker):
    """Manda versiones, decisión y huellas (no los textos), e ignora ids que no mandó."""
    cuenta.docs = [documento(cuenta, D1, 2, "Aprobado", "hoy", ["hola"]), documento(cuenta, D2)]
    mocker.patch.object(cuenta, "ctr_empresa_propia", return_value={"_id": CLI})
    llamar = mocker.patch.object(cuenta, "sync_llamar", side_effect=[
        {"enviando": 3, "sin_contrato": 8, "decisiones": [D1, "ajeno"]}, {"estatus": "Aceptado"}])

    res = cuenta.sync_cuadrar_documentos(cuenta.con)

    primera, segunda = (c.args for c in llamar.call_args_list)
    assert primera[1:] == ("cuadrar_documentos", {"documentos": [
        alla(cuenta, D1, 2, "Aprobado", "hoy", ["hola"]), alla(cuenta, D2)], "borrados": []})
    assert segunda[1] == "decision_documento" and segunda[2]["documento_id"] == D1
    assert res == {"enviando": 3, "borrando": 0, "sin_contrato": 8, "sin_tocar": [], "decisiones": 1, "errores": []}


@pytest.mark.unit
@pytest.mark.target("sync_cuadrar_documentos")
@pytest.mark.parametrize("error, llamadas", [({"status": 409}, 3), ({"red": True}, 2)])
def test_una_decision_rechazada_se_reporta_y_sin_red_se_corta(cuenta, mocker, error, llamadas):
    from lkf_addons.accesos.contratistas_sync import SyncError

    cuenta.docs = [documento(cuenta, D1, decision="Aprobado"), documento(cuenta, D2, decision="Aprobado")]
    mocker.patch.object(cuenta, "ctr_empresa_propia", return_value={"_id": CLI})
    fallo = SyncError("no", **error)
    llamar = mocker.patch.object(cuenta, "sync_llamar", side_effect=[{"decisiones": [D1, D2]}, fallo, fallo])

    res = cuenta.sync_cuadrar_documentos(cuenta.con)
    assert llamar.call_count == llamadas
    assert res["decisiones"] == 0 and res["errores"][0] == {"documento": D1, "error": "no"}


@pytest.mark.unit
@pytest.mark.target("diaria_reenvio_documentos")
def test_una_conexion_caida_no_frena_a_las_demas(cuenta, mocker):
    bien = {"enviando": 1, "borrando": 0, "sin_contrato": 2, "sin_tocar": ["x"], "decisiones": 1, "errores": []}
    mocker.patch.object(cuenta, "_ctr_find", return_value=[{"_id": "mala"}, {"_id": "buena"}])
    mocker.patch.object(cuenta, "sync_cuadrar_documentos", side_effect=[Exception("no respondió"), bien])

    assert cuenta.diaria_reenvio_documentos() == {
        **bien, "conexiones": 2, "errores": [{"conexion": "mala", "error": "no respondió"}]}


@pytest.mark.unit
@pytest.mark.target("diaria_reenvio_documentos")
@pytest.mark.parametrize("sin", ["forma", "conexiones"])
def test_cuenta_que_no_es_cliente_se_omite(cuenta, mocker, sin):
    if sin == "forma":
        cuenta.CONEXIONES_FORM = None
    else:
        mocker.patch.object(cuenta, "_ctr_find", return_value=[])

    assert "omitida" in cuenta.diaria_reenvio_documentos()


@pytest.mark.unit
@pytest.mark.target("correr_tareas_diarias", "diaria_contratistas")
def test_un_recalculo_manual_solo_omite_la_tarea_de_contratistas(cuenta, mocker):
    """Si falla, un recálculo a mano a las 3:00 deja la noche sin reenvío."""
    cuenta.CUMPLIMIENTO_FORM = cuenta.EMPRESAS_FORM = 5
    mocker.patch.object(cuenta, "diaria_reenvio_documentos", return_value={"conexiones": 1})
    recalcular = mocker.patch.object(cuenta, "recalcular_cumplimiento", return_value=[])

    with cuenta.RECALCULO:
        res = cuenta.correr_tareas_diarias()
    assert "omitida" in res["contratistas"] and res["reenvio_documentos"] == {"conexiones": 1}
    recalcular.assert_not_called()

    assert cuenta.correr_tareas_diarias()["contratistas"]["contratos"] == 0
    assert not cuenta.RECALCULO.locked()
