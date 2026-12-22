# coding: utf-8

"""Contratistas: el motor de cumplimiento (ME-15) al cambiar de año.

Diciembre vence el 17 de enero. Antes, el primer recálculo de enero borraba
todas las filas del año anterior: se perdía lo pendiente, los estados fijados
a mano y el historial. Se corren a mano (no están en test_unit_cases.py).
"""

from datetime import date

import pytest

from ..data.contratistas_data import CLIENTE, CONTRATISTA, REQUERIMIENTO_ID
from .test_unit_motor import REQ_MENSUAL_ID, cache_reqs
from .test_unit_motor import contrato as contrato_motor

pytestmark = pytest.mark.back("sanic")

ENERO = date(2027, 1, 5)
CONTRATO_ID = "6900000000000000000000d1"


def contrato(acc, inicio, fin):
    return {**contrato_motor(acc, inicio, fin), "_id": CONTRATO_ID}


class Forma:
    """La forma Cumplimiento de requerimientos en memoria: lo que el motor crea, cambia y borra."""

    def __init__(self, acc, mocker):
        self.acc, self.mocker, self.rows, self.n = acc, mocker, {}, 0
        self.f = acc.ctr_f["cumplimiento_de_requerimientos"]
        acc.CUMPLIMIENTO_FORM, acc.CONTRATOS_FORM, acc.REQUERIMIENTOS_FORM = 1, 2, 3
        api = mocker.patch.object(acc, "lkf_api")
        api.get_metadata.return_value = {}
        api.post_forms_answers_list.side_effect = self.crear
        api.patch_multi_record.side_effect = self.cambiar
        api.patch_record_list.side_effect = self.borrar
        self.hoy(date(2026, 12, 22))

    def hoy(self, dia):
        self.mocker.patch.object(self.acc, "_ctr_hoy", return_value=dia)

    def buscar(self, rec=None):
        """_ctr_find sobre esta forma y, si se pide, el contrato."""
        acc = self.acc
        self.mocker.patch.object(acc, "_ctr_find", side_effect=lambda form, *a, **k: (
            list(self.rows.values()) if form == acc.CUMPLIMIENTO_FORM
            else [rec] if rec and form == acc.CONTRATOS_FORM else []))

    def crear(self, filas):
        for x in filas:
            self.n += 1
            self.rows[f"fila{self.n}"] = {"_id": f"fila{self.n}", "answers": dict(x["answers"])}
        return [{"status_code": 201} for _ in filas]

    def cambiar(self, answers, _form, record_id):
        for i in record_id:
            self.rows[i]["answers"].update(answers)
        return {"status_code": 202}

    def borrar(self, data):
        for uri in data["deleted_objects"]:
            del self.rows[uri.rstrip("/").split("/")[-1]]
        return [(0, {"status_code": 202})]

    def recalcular(self, rec, cache):
        acc = self.acc
        filas = acc._cum_con_anteriores(lambda anio: acc._cum_filas_contrato(rec, cache, anio), list(self.rows.values()))
        return acc._cum_sincronizar(filas, list(self.rows.values()), CLIENTE, cache)

    def fila(self, clave):
        return next((r["answers"] for r in self.rows.values() if r["answers"][self.f["periodo_clave"]] == clave), None)

    def claves(self):
        return sorted(r["answers"][self.f["periodo_clave"]] for r in self.rows.values())


def con_docs(docs=()):
    return {**cache_reqs(), f"docs:{CONTRATISTA}": list(docs)}


def documento(acc, clave, decision="Aprobado", vigencia_fin=None):
    from lkf_addons.accesos.contratistas_contratos import opt

    f = acc.ctr_f["documentos_de_cumplimiento"]
    return {"_id": f"doc-{clave}", "answers": {
        f["requerimiento_id"]: REQ_MENSUAL_ID, f["periodo_clave"]: clave, f["dueno_empresa_id"]: CONTRATISTA,
        f["vigencia_fin"]: vigencia_fin, f["compartido_con"]: [{f["compartido_con_id"]: CLIENTE}],
        f["aprobaciones"]: [{f["aprobacion_cliente_id"]: CLIENTE, f["aprobacion_decision"]: opt(decision)}]}}


MESES_2026 = [f"2026-{m:02d}" for m in range(1, 13)]
MESES_2027 = [f"2027-{m:02d}" for m in range(1, 13)]


@pytest.mark.unit
@pytest.mark.target("_cum_con_anteriores")
def test_enero_conserva_el_anio_anterior_y_sus_estados_manuales(accesos_no_api, mocker):
    """
    En enero el motor agrega los periodos del año nuevo sin borrar los de 2026,
    y respeta lo que el cliente fijó a mano. Si falla, cada 1 de enero se
    pierde el historial de cumplimiento y lo que vence ese mes.
    """
    from lkf_addons.accesos.contratistas_contratos import opt

    acc = accesos_no_api
    forma = Forma(acc, mocker)
    rec = contrato(acc, "2026-01-01", "2027-12-31")
    forma.recalcular(rec, con_docs())
    assert forma.claves() == sorted(MESES_2026 + ["unico"])
    forma.fila("2026-05").update({forma.f["estado_manual"]: opt("No aplica"), forma.f["motivo_manual"]: "Sin personal"})

    forma.hoy(ENERO)
    res = forma.recalcular(rec, con_docs())

    assert res["borradas"] == 0, "El cambio de año borró filas"
    assert forma.claves() == sorted(MESES_2026 + MESES_2027 + ["unico"])
    assert forma.fila("2026-05")[forma.f["motivo_manual"]] == "Sin personal"
    assert forma.fila("2026-12")[forma.f["estado"]] == opt("En plazo")
    # Repetir no crea ni borra nada.
    assert {k: v for k, v in forma.recalcular(rec, con_docs()).items() if k != "estados"} == {
        "creadas": 0, "actualizadas": 0, "borradas": 0}


@pytest.mark.unit
@pytest.mark.target("_cum_con_anteriores")
def test_diciembre_se_sigue_actualizando_en_enero(accesos_no_api, mocker):
    """
    Diciembre pasa a Por revisar y a Cumplido en enero, y a Por subir si nadie
    lo entregó. Un periodo del año pasado ya aprobado no vuelve a pendiente
    porque su documento venza después. Si falla, el contratista entrega
    diciembre y sigue saliendo pendiente.
    """
    from lkf_addons.accesos.contratistas_contratos import opt

    acc = accesos_no_api
    forma = Forma(acc, mocker)
    rec, estado = contrato(acc, "2026-01-01", "2027-12-31"), forma.f["estado"]
    forma.recalcular(rec, con_docs())

    forma.hoy(ENERO)
    forma.recalcular(rec, con_docs([documento(acc, "2026-12", "Pendiente")]))
    assert forma.fila("2026-12")[estado] == opt("Por revisar")
    forma.hoy(date(2027, 2, 20))
    forma.recalcular(rec, con_docs([documento(acc, "2026-12", vigencia_fin="2027-02-10"),
                                    documento(acc, "2027-01", vigencia_fin="2027-02-10")]))
    assert forma.fila("2026-12")[estado] == opt("Cumplido")
    assert forma.fila("2027-01")[estado] == opt("Vencido"), "En el año en curso la vigencia sí cuenta"
    forma.recalcular(rec, con_docs())
    assert forma.fila("2026-12")[estado] == opt("Por subir")
    # Lo que ya estaba vencido en 2026 no se perdona solo por cambiar de año.
    forma.recalcular(rec, con_docs([documento(acc, "2026-03", vigencia_fin="2026-06-30")]))
    assert forma.fila("2026-03")[estado] == opt("Vencido")


@pytest.mark.unit
@pytest.mark.target("_cum_con_anteriores")
def test_no_aparecen_adeudos_viejos_que_nunca_se_pidieron(accesos_no_api, mocker):
    """
    Un contrato de 2025 recalculado hoy no recibe de golpe los meses de 2025.
    En enero sí se crea diciembre si faltaba, porque aún no vence. Si falla, al
    instalar el cambio los contratos amanecen con adeudos que nadie pidió.
    """
    acc = accesos_no_api
    forma = Forma(acc, mocker)
    rec = contrato(acc, "2025-03-01", "2027-12-31")
    forma.recalcular(rec, con_docs())
    assert forma.claves() == sorted(MESES_2026 + ["unico"])

    forma.rows.clear()
    forma.hoy(ENERO)
    forma.recalcular(rec, con_docs())
    assert forma.claves() == sorted(["2026-12"] + MESES_2027 + ["unico"])


@pytest.mark.unit
@pytest.mark.target("_cum_con_anteriores")
def test_quitar_el_servicio_en_enero_tambien_quita_lo_del_anio_anterior(accesos_no_api, mocker):
    """
    Conservar el año anterior no cambia la regla de siempre: lo que el
    contrato ya no pide se borra. Si falla, un servicio quitado deja al
    contrato pendiente para siempre.
    """
    acc = accesos_no_api
    fc = acc.ctr_f["contratos_de_servicio"]
    forma = Forma(acc, mocker)
    rec = contrato(acc, "2026-01-01", "2027-12-31")
    forma.recalcular(rec, con_docs())
    forma.hoy(ENERO)
    rec["answers"][fc["servicios"]] = []
    forma.recalcular(rec, con_docs())
    assert forma.rows == {}


@pytest.mark.unit
@pytest.mark.target("_cum_con_anteriores")
def test_contrato_que_termino_en_diciembre_conserva_sus_filas(accesos_no_api, mocker):
    """
    Un contrato que terminó el 31 de diciembre sigue pidiendo su diciembre en
    enero y conserva su historial (también en 2028), sin pedir meses nuevos.
    Si falla, se borra todo el expediente del contrato al cambiar de año.
    """
    acc = accesos_no_api
    forma = Forma(acc, mocker)
    rec = contrato(acc, "2026-01-01", "2026-12-31")
    forma.recalcular(rec, con_docs())
    for dia in (ENERO, date(2028, 1, 5)):
        forma.hoy(dia)
        assert forma.recalcular(rec, con_docs())["borradas"] == 0
        assert forma.claves() == sorted(MESES_2026 + ["unico"])


@pytest.mark.unit
@pytest.mark.target("_cum_filas_relacion")
def test_lo_asignado_a_la_relacion_tambien_conserva_diciembre(accesos_no_api, mocker):
    """
    Los requerimientos generales del contratista (sin contrato) siguen la
    misma regla. Si falla, la pestaña Requerimientos del contratista no
    muestra diciembre en enero.
    """
    acc = accesos_no_api
    fr = acc.ctr_f["relaciones_entre_empresas"]
    forma = Forma(acc, mocker)
    rel = {"_id": "relacion", "answers": {
        fr["cliente_id"]: CLIENTE, fr["contratista_id"]: CONTRATISTA, fr["fecha_alta"]: "2026-10-15",
        fr["requerimientos_asignados"]: [{fr["requerimientos_asignados_id"]: i} for i in (REQ_MENSUAL_ID, REQUERIMIENTO_ID)]}}

    def recalcular():
        cache, rows = con_docs(), list(forma.rows.values())
        filas = acc._cum_con_anteriores(lambda anio: acc._cum_filas_relacion(rel, cache, anio), rows)
        return acc._cum_sincronizar(filas, rows, CLIENTE, cache)

    recalcular()
    forma.hoy(ENERO)
    assert recalcular()["borradas"] == 0
    assert forma.claves() == sorted(["2026-10", "2026-11", "2026-12"] + MESES_2027 + ["unico"])


@pytest.mark.unit
@pytest.mark.target("cum_filas_que_cuentan")
def test_del_anio_anterior_solo_cuenta_lo_que_falta(accesos_no_api, mocker):
    """
    En los % y el estatus entra el año en curso más lo pendiente de antes; lo
    ya resuelto es historial. Si falla, un contrato con adeudos de 2026
    amanece Activo, o su % queda inflado por lo que ya cumplió.
    """
    from lkf_addons.accesos.contratistas_contratos import opt

    acc = accesos_no_api
    f = acc.ctr_f["cumplimiento_de_requerimientos"]
    mocker.patch.object(acc, "_ctr_hoy", return_value=ENERO)

    def cuenta(clave, fin, estado, manual=None, contrato_id="c"):
        def fila(**x):
            return {"answers": {f[k]: v for k, v in {
                "periodo_clave": clave, "periodo_fin": fin, "estado": opt(estado),
                "estado_manual": manual and opt(manual), "contrato_id": contrato_id, **x}.items()}}
        # La segunda fila dice que el contrato ya se recalculó en 2027.
        rows = [fila(), fila(periodo_clave="2027-02", periodo_fin="2027-02-28")]
        return rows[0] in acc.cum_filas_que_cuentan(rows)

    for estado in ("Por subir", "En plazo", "Por revisar", "Rechazado", "Vencido"):
        assert cuenta("2026-12", "2026-12-31", estado), estado
    for estado in ("Cumplido", "En ceros", "No aplica"):
        assert not cuenta("2026-12", "2026-12-31", estado), estado
    assert not cuenta("2026-12", "2026-12-31", "Por subir", manual="No aplica")
    assert cuenta("2027-01", "2027-01-31", "Cumplido")
    assert cuenta("unico", "2027-06-30", "Cumplido")
    assert not cuenta("unico", "2026-12-31", "Por subir"), "Un contrato terminado ya no pide sus únicos"
    # El de la relación se renueva cada año: cuenta aunque no se haya recalculado.
    assert cuenta("unico", "2026-12-31", "Cumplido", contrato_id=None)


@pytest.mark.unit
@pytest.mark.target("list_cumplimiento")
def test_listar_sin_anio_no_mezcla_el_historial(accesos_no_api, mocker):
    """
    Sin año, la lista trae lo vigente y lo pendiente; un contrato que ya
    terminó muestra todo lo suyo. Si falla, el contrato lista dos años de
    periodos o el terminado sale vacío.
    """
    acc = accesos_no_api
    forma = Forma(acc, mocker)
    rec = contrato(acc, "2026-01-01", "2027-12-31")
    forma.recalcular(rec, con_docs([documento(acc, "2026-11")]))
    forma.hoy(ENERO)
    forma.recalcular(rec, con_docs([documento(acc, "2026-11")]))
    mocker.patch.object(acc, "ctr_empresa_activa_id", return_value=CLIENTE)
    forma.buscar()

    def claves(fin):
        mocker.patch.object(acc, "_ctr_contrato_visible", return_value=contrato(acc, "2026-01-01", fin))
        return {x["periodo"]["clave"] for x in acc.list_cumplimiento(contrato_id=CONTRATO_ID)}

    vivas = claves("2027-12-31")
    assert "2026-11" not in vivas and {"2026-10", "2026-12", "2027-01", "unico"} <= vivas
    assert "2026-11" in claves("2026-12-31")


def terminado(acc, mocker, docs):
    """Contrato que terminó el 2026-12-31, ya recalculado el 2027-02-20."""
    forma = Forma(acc, mocker)
    rec = contrato(acc, "2026-01-01", "2026-12-31")
    forma.recalcular(rec, con_docs(docs))
    forma.hoy(date(2027, 2, 20))
    forma.recalcular(rec, con_docs(docs))
    forma.buscar(rec)
    return forma, rec


@pytest.mark.unit
@pytest.mark.target("recalcular_contrato")
def test_contrato_terminado_conserva_su_porcentaje(accesos_no_api, mocker):
    """
    Un contrato terminado al 100 % sigue al 100 % aunque sus documentos venzan
    después. Si falla, su % baja solo con el tiempo y se avisa al contratista
    por un contrato que ya cumplió.
    """
    acc = accesos_no_api
    f, fc = acc.ctr_f["documentos_de_cumplimiento"], acc.ctr_f["contratos_de_servicio"]
    unico = documento(acc, None, vigencia_fin="2027-02-10")
    unico["answers"][f["requerimiento_id"]] = REQUERIMIENTO_ID
    docs = [unico, *(documento(acc, c, vigencia_fin="2027-02-10") for c in MESES_2026)]
    forma, rec = terminado(acc, mocker, docs)
    mocker.patch.object(acc, "_ctr_get", return_value=rec)
    mocker.patch.object(acc, "sync_es_espejo", return_value=False)
    mocker.patch.object(acc, "sync_cumplimiento_seguro", return_value=None)
    mocker.patch.object(acc, "ctr_calcular_estatus", return_value="Vencido")
    mocker.patch.object(acc, "_ctr_evento")
    patch = mocker.patch.object(acc, "_ctr_patch")

    assert acc.recalcular_contrato(CONTRATO_ID, con_docs(docs))["cumplimiento_pct"] == 100
    assert patch.call_args[0][2][fc["cumplimiento_contrato_pct"]] == 100
    assert acc._ntf_incumplimientos("relacion") == []


@pytest.mark.unit
@pytest.mark.target("recalcular_contrato", "_ctr_limitantes_pendientes")
def test_lo_pendiente_de_2026_baja_el_porcentaje_y_detiene_el_contrato(accesos_no_api, mocker):
    """
    En enero, un contrato vigente que debe diciembre sigue En documentación;
    los otros 11 meses ya cumplidos no cuentan en su %. Si falla, el contrato
    amanece Activo el 1 de enero sin que entreguen lo que falta.
    """
    acc = accesos_no_api
    docs = [documento(acc, c) for c in MESES_2026[:11]]
    forma = Forma(acc, mocker)
    rec = contrato(acc, "2026-01-01", "2027-12-31")
    forma.recalcular(rec, con_docs(docs))
    forma.hoy(ENERO)
    forma.buscar(rec)
    mocker.patch.object(acc, "_ctr_get", return_value=rec)
    mocker.patch.object(acc, "sync_es_espejo", return_value=False)
    mocker.patch.object(acc, "sync_cumplimiento_seguro", return_value=None)
    mocker.patch.object(acc, "_ctr_evento")
    mocker.patch.object(acc, "_ctr_patch")

    res = acc.recalcular_contrato(CONTRATO_ID, con_docs(docs))
    assert res["estatus"] == "En documentación"
    # Cuentan diciembre, enero y el único: ninguno entregado.
    assert res["cumplimiento_pct"] == 0
    avisos = [p["clave"] for g in acc._ntf_incumplimientos("relacion") for p in g["periodos"]]
    assert "2026-11" not in avisos


@pytest.mark.unit
@pytest.mark.target("_ntf_incumplimientos")
def test_un_contrato_terminado_no_avisa_para_siempre_su_unico(accesos_no_api, mocker):
    """
    De un contrato terminado se siguen avisando los meses que quedó a deber,
    no su documento único. Si falla, el contratista recibe para siempre
    "vigente: No entregado" de un contrato que ya no existe.
    """
    acc = accesos_no_api
    terminado(acc, mocker, [])
    claves = {p["clave"] for g in acc._ntf_incumplimientos("relacion") for p in g["periodos"]}
    assert "unico" not in claves and "2026-12" in claves


@pytest.mark.unit
@pytest.mark.target("_cd_contexto")
def test_la_matriz_del_contratista_ve_2026_y_no_pide_de_mas_en_2027(accesos_no_api, mocker):
    """
    Con el contrato ya terminado, Cumplimiento documental de 2026 conserva el
    requerimiento (diciembre vence en enero) y 2027 no lo pide. Un "No aplica"
    de otro contrato vigente no se pierde por el terminado. Si falla, el
    contratista no puede ver ni subir diciembre, o se le pide un año de más.
    """
    from lkf_addons.accesos.contratistas_contratos import opt

    acc = accesos_no_api
    forma, rec = terminado(acc, mocker, [])
    unico = dict(forma.fila("unico"))
    unico.update({forma.f["contrato_id"]: "otro", forma.f["periodo_fin"]: "2027-12-31",
                  forma.f["estado_manual"]: opt("No aplica")})
    forma.rows["otro"] = {"_id": "otro", "answers": unico}
    mocker.patch.object(acc, "_ctr_find", side_effect=lambda form, *a, **k: (
        list(forma.rows.values()) if form == acc.CUMPLIMIENTO_FORM
        else [{"_id": REQ_MENSUAL_ID}, {"_id": REQUERIMIENTO_ID}] if form == acc.REQUERIMIENTOS_FORM
        else [rec] if form == acc.CONTRATOS_FORM else []))
    mocker.patch.object(acc, "req_out", side_effect=lambda r: {"id": r["_id"], "nombre": "", "requiere_acuse": False})
    mocker.patch.object(acc, "_cum_requerimiento", side_effect=lambda i, cache: {"id": i})

    def exigidos(anio):
        reqs, _, no_aplica = acc._cd_contexto(CONTRATISTA, anio)
        return {o["id"] for o, _ in reqs}, no_aplica

    assert REQ_MENSUAL_ID in exigidos(2026)[0]
    ids, no_aplica = exigidos(2027)
    assert ids == {REQUERIMIENTO_ID}
    assert (REQUERIMIENTO_ID, "unico") in no_aplica


@pytest.mark.unit
@pytest.mark.target("cum_filas_que_cuentan")
def test_en_enero_nada_se_vacia_antes_de_recalcular(accesos_no_api, mocker):
    """
    El 2 de enero nadie ha recalculado: solo existen las filas de 2026. Un
    contrato vigente sigue contando con ellas y se sigue exigiendo en 2027; uno
    que terminó en diciembre, no. Si falla, el contratista amanece sin sus
    requerimientos en la matriz y los empleados con su % vacío.
    """
    acc = accesos_no_api
    docs = [documento(acc, c) for c in MESES_2026[:11]]
    forma = Forma(acc, mocker)
    forma.recalcular(contrato(acc, "2026-01-01", "2027-12-31"), con_docs(docs))
    forma.hoy(date(2027, 1, 2))

    def claves(rows):
        return {r["answers"][forma.f["periodo_clave"]] for r in rows if r["answers"][forma.f["periodo_clave"]] != "unico"}

    rows = list(forma.rows.values())
    forma.buscar(contrato(acc, "2026-01-01", "2027-12-31"))
    assert claves(acc.cum_filas_que_cuentan(rows)) == set(MESES_2026)
    assert claves(acc.cum_filas_vigentes(rows, 2027)) == set(MESES_2026)

    forma.buscar(contrato(acc, "2026-01-01", "2026-12-31"))
    assert claves(acc.cum_filas_que_cuentan(rows)) == {"2026-12"}
    assert claves(acc.cum_filas_vigentes(rows, 2027)) == set()


@pytest.mark.unit
@pytest.mark.target("_ntf_mensaje", "_ntf_incumplimientos")
def test_el_aviso_nombra_solo_los_anios_que_se_deben(accesos_no_api, mocker):
    """
    Si en enero solo se debe diciembre, el aviso dice 2026, no "2026 y 2027".
    Si falla, el mensaje al contratista reclama un año que apenas empieza.
    """
    acc = accesos_no_api
    docs = [documento(acc, c) for c in MESES_2026[:11]]
    forma, _ = terminado(acc, mocker, docs)
    grupos = acc._ntf_incumplimientos("relacion")
    assert [p["clave"] for g in grupos for p in g["periodos"]] == ["2026-12"]
    assert "no se cumplieron en 2026:" in acc._ntf_mensaje(None, "Cliente", grupos, 2027)


EMPLEADO_ID = "6900000000000000000000e9"
PERFIL_ID = "6900000000000000000000b9"


def caseta(acc, mocker, docs=(), guardar=True, alta=None, reqs=(REQ_MENSUAL_ID,)):
    """Empleado con un requerimiento mensual limitante, en la caseta el 5 de enero de 2027.
    `docs` son los meses entregados y aprobados."""
    f, fd = acc.ctr_f["contratos_de_servicio"], acc.ctr_f["documentos_de_cumplimiento"]
    forma = Forma(acc, mocker)
    rec = contrato(acc, "2026-01-01", "2027-12-31")
    rec["answers"].update({f["servicios"]: [], f["estatus_manual"]: None, f["empleados"]: [{
        f["empleado_id"]: EMPLEADO_ID, f["empleado"]: "Juan", f["empleado_perfil_id"]: PERFIL_ID,
        f["empleado_fecha_alta"]: alta}],
        f["perfiles"]: [{f["perfil_id"]: PERFIL_ID}]})
    entregados = []
    for clave in docs:
        d = documento(acc, clave)
        d["answers"][fd["dueno_empleado_id"]] = EMPLEADO_ID
        entregados.append(d)
    cache = {**con_docs(entregados), f"rec:{PERFIL_ID}": list(reqs)}
    for i in reqs:
        cache[f"req:{i}"].update(ambito="Persona", nombre="IMSS")
    if guardar:
        forma.recalcular(rec, cache)
        assert forma.rows, "El contrato no le pidió nada al empleado"
    forma.hoy(ENERO)
    forma.buscar(rec)
    forma.recalcular_caseta = lambda: forma.recalcular(rec, dict(cache))
    return forma, lambda: [(p.get("periodo"), p["estado"]) for p in acc._acc_limitantes(rec, EMPLEADO_ID, dict(cache))]


@pytest.mark.unit
@pytest.mark.target("_acc_limitantes")
def test_la_caseta_detiene_en_enero_lo_que_se_debe_de_2026(accesos_no_api, mocker):
    """
    Con enero entregado, un empleado que debe marzo o diciembre de 2026 no
    pasa, y el motivo dice el mes. Si falla, el cambio de año le perdona a la
    caseta los documentos que nunca se entregaron.
    """
    acc = accesos_no_api
    pagados = [c for c in MESES_2026 if c not in ("2026-03", "2026-12")] + ["2027-01"]
    forma, pendientes = caseta(acc, mocker, pagados)
    debe = [("2026-03", "Por subir"), ("2026-12", "Sin documento")]
    assert pendientes() == debe
    # Igual después de que el motor recalcula en enero.
    forma.recalcular_caseta()
    assert pendientes() == debe
    # En diciembre de 2026 la caseta pedía lo mismo.
    forma.hoy(date(2026, 12, 22))
    assert pendientes() == debe


@pytest.mark.unit
@pytest.mark.target("_acc_limitantes")
def test_la_caseta_deja_pasar_con_2026_resuelto(accesos_no_api, mocker):
    """
    Con todo entregado pasa, y un mes que el cliente marcó "No aplica" no lo
    detiene. Si falla, la caseta rechaza en enero a quien está al día.
    """
    from lkf_addons.accesos.contratistas_contratos import opt

    acc = accesos_no_api
    forma, pendientes = caseta(acc, mocker, [c for c in MESES_2026 if c != "2026-03"] + ["2027-01"])
    assert pendientes() == [("2026-03", "Por subir")]
    forma.fila("2026-03")[forma.f["estado_manual"]] = opt("No aplica")
    assert pendientes() == []


@pytest.mark.unit
@pytest.mark.target("_acc_limitantes")
def test_la_caseta_no_inventa_adeudos_de_2026(accesos_no_api, mocker):
    """
    Si el motor nunca pidió los meses de 2026, la caseta solo pide diciembre,
    que aún no vence. Si falla, detiene por adeudos que nadie le avisó.
    """
    acc = accesos_no_api
    _, pendientes = caseta(acc, mocker, ["2027-01"], guardar=False)
    assert pendientes() == [("2026-12", "Sin documento")]


@pytest.mark.unit
@pytest.mark.target("_acc_limitantes")
def test_la_caseta_no_repite_el_unico_ni_pide_antes_del_alta(accesos_no_api, mocker):
    """
    Un documento único pendiente sale una sola vez, y a quien entró en agosto
    no se le piden los meses de antes. Si falla, el guardia lee motivos
    repetidos o detiene a alguien por meses en que no trabajaba ahí.
    """
    acc = accesos_no_api
    forma, pendientes = caseta(acc, mocker, ["2027-01"], alta="2026-08-15", reqs=(REQUERIMIENTO_ID, REQ_MENSUAL_ID))
    esperado = [(None, "Por subir"), *((f"2026-{m:02d}", "Por subir") for m in range(8, 12)), ("2026-12", "Sin documento")]
    assert sorted(pendientes(), key=str) == sorted(esperado, key=str)
    # Sin la forma de cumplimiento instalada no truena: pide lo que aún no vence.
    acc.CUMPLIMIENTO_FORM = None
    assert sorted(pendientes(), key=str) == sorted([(None, "Por subir"), ("2026-12", "Sin documento")], key=str)


@pytest.mark.unit
@pytest.mark.target("empleado_puede_entrar")
def test_el_motivo_de_un_vencido_dice_mes_y_vigencia(accesos_no_api, mocker):
    """
    El guardia lee qué mes está vencido, no solo hasta cuándo valía. Si falla,
    en enero no se distingue un vencido de 2026 de uno de 2027.
    """
    acc = accesos_no_api
    mocker.patch.object(acc, "_acc_empleado", return_value={"_id": EMPLEADO_ID, "answers": {}})
    mocker.patch.object(acc, "emp_out", return_value={"id": EMPLEADO_ID, "estatus": "Activo", "empresa": {"id": CONTRATISTA}})
    mocker.patch.object(acc, "suspension_empleado", return_value=None)
    mocker.patch.object(acc, "_acc_propia_id", return_value=CLIENTE)
    mocker.patch.object(acc, "_acc_contratos", return_value=([contrato(acc, "2026-01-01", "2027-12-31")], []))
    mocker.patch.object(acc, "_acc_limitantes", return_value=[
        {"requerimiento": "IMSS", "estado": "Vencido", "periodo": "2026-03", "vigencia_fin": "2026-06-30"}])
    assert acc.empleado_puede_entrar(EMPLEADO_ID)["motivos"] == ["IMSS: Vencido (2026-03, vigencia 2026-06-30)"]
