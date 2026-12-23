# coding: utf-8

"""Contratistas: % de una relación, matriz por año y candado del recálculo.

Back: contratistas_cumplimiento.py (recalcular_relacion, list_cumplimiento) y
candado_procesos.py. Se corren a mano (no están en test_unit_cases.py).
"""

import subprocess
import sys
from datetime import date

import pytest

from ..data.contratistas_data import CLIENTE, CONTRATISTA
from .test_unit_cambio_anio import CONTRATO_ID, Forma, con_docs, contrato

pytestmark = pytest.mark.back("sanic")

RELACION_ID = "6900000000000000000000e5"
RELACIONES = 9


class Relacion(Forma):
    """Además de las filas, guarda en memoria la relación."""

    def __init__(self, acc, mocker, pct=None):
        super().__init__(acc, mocker)
        acc.RELACIONES_FORM = RELACIONES
        self.fr = acc.ctr_f["relaciones_entre_empresas"]
        self.rel = {"_id": RELACION_ID, "answers": {
            self.fr["cliente_id"]: CLIENTE, self.fr["contratista_id"]: CONTRATISTA, self.fr["folio"]: "R-0001"}}
        if pct is not None:
            self.rel["answers"][self.fr["cumplimiento_pct"]] = pct
        self.buscar()
        mocker.patch.object(acc, "_ctr_get", return_value=self.rel)
        self.patch = mocker.patch.object(acc, "_ctr_patch")
        # Sin requerimientos asignados: las filas de los contratos son las que cuentan.
        mocker.patch.object(acc, "_cum_sincronizar", return_value={
            "creadas": 0, "actualizadas": 0, "borradas": 0, "estados": []})

    def poner(self, *estados, manual=None):
        """Una fila de contrato por estado; `manual` se fija en la última."""
        from lkf_addons.accesos.contratistas_contratos import opt

        f = self.f
        for i, estado in enumerate(estados):
            self.rows[f"x{i}"] = {"_id": f"x{i}", "answers": {
                f["relacion_id"]: RELACION_ID, f["contrato_id"]: CONTRATO_ID, f["periodo_clave"]: "unico",
                f["periodo_inicio"]: "2026-01-01", f["periodo_fin"]: "2026-12-31", f["estado"]: opt(estado)}}
        if manual:
            self.rows[f"x{len(estados) - 1}"]["answers"][f["estado_manual"]] = opt(manual)

    def guardado(self):
        assert self.patch.call_count == 1
        return self.patch.call_args.args[2]


@pytest.mark.unit
@pytest.mark.target("recalcular_relacion")
def test_el_pct_de_la_relacion_junta_las_filas_de_sus_contratos(accesos_no_api, mocker):
    """
    El % es aceptadas entre aplicables, contando los contratos de la relación. Si
    falla, la lista de contratistas dice un número y el contrato otro.
    """
    forma = Relacion(accesos_no_api, mocker)
    forma.poner("Cumplido", "En ceros", "Por subir", "Por transcurrir")
    res = accesos_no_api.recalcular_relacion(RELACION_ID)
    assert res["cumplimiento_pct"] == 67, "Por transcurrir no cuenta: son 2 de 3"
    assert forma.guardado()[forma.fr["cumplimiento_pct"]] == 67


@pytest.mark.unit
@pytest.mark.target("recalcular_relacion")
def test_el_estado_que_fijo_el_cliente_manda_en_el_pct(accesos_no_api, mocker):
    """Una fila fijada a mano en No aplica sale del cálculo aunque el motor la tenga pendiente."""
    forma = Relacion(accesos_no_api, mocker)
    forma.poner("Cumplido", "Por subir", manual="No aplica")
    assert accesos_no_api.recalcular_relacion(RELACION_ID)["cumplimiento_pct"] == 100


@pytest.mark.unit
@pytest.mark.target("recalcular_relacion")
def test_una_relacion_sin_nada_que_pedir_se_queda_sin_pct(accesos_no_api, mocker):
    """
    Sin filas aplicables el % se borra, no queda el viejo ni un 100 %. Si falla,
    un contratista al que ya no se le pide nada sigue saliendo incumplido.
    """
    forma = Relacion(accesos_no_api, mocker, pct=40)
    assert accesos_no_api.recalcular_relacion(RELACION_ID)["cumplimiento_pct"] is None
    assert forma.fr["cumplimiento_pct"] not in forma.guardado()


@pytest.mark.unit
@pytest.mark.target("recalcular_relacion")
def test_un_pct_que_no_cambio_no_se_vuelve_a_guardar(accesos_no_api, mocker):
    """La corrida diaria no debe escribir en LinkaForm lo que ya está igual."""
    forma = Relacion(accesos_no_api, mocker, pct=50)
    forma.poner("Cumplido", "Por subir")
    accesos_no_api.recalcular_relacion(RELACION_ID)
    forma.patch.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("recalcular_relacion")
def test_solo_filas_no_toca_el_pct(accesos_no_api, mocker):
    """
    La primera vuelta del recálculo general solo pone filas: el % espera a que
    terminen los contratos. Si falla, se guarda un % a medias.
    """
    forma = Relacion(accesos_no_api, mocker, pct=10)
    forma.poner("Cumplido")
    assert "cumplimiento_pct" not in accesos_no_api.recalcular_relacion(RELACION_ID, solo_filas=True)
    forma.patch.assert_not_called()


# ------------------------------------------------------------ matriz por año


def _cumple(answers, cond):
    """Lo mínimo del lenguaje de consulta de Mongo que usa list_cumplimiento."""
    import re

    for k, v in cond.items():
        if k == "$or":
            if not any(_cumple(answers, c) for c in v):
                return False
            continue
        valor = answers.get(k.replace("answers.", "")) or ""
        reglas = v if isinstance(v, dict) else {"$eq": v}
        for op, x in reglas.items():
            ok = {"$eq": lambda: valor == x, "$in": lambda: (valor or None) in x or valor in x,
                  "$gte": lambda: valor >= x, "$lte": lambda: valor <= x,
                  "$regex": lambda: bool(re.search(x, valor))}[op]()
            if not ok:
                return False
    return True


def claves_de_la_matriz(acc, mocker, inicio, fin, anio):
    """
    Periodos que la matriz de `anio` muestra de un contrato. Los de vigencia única
    se piden solo en los años que toca el contrato. Si falla, la matriz de 2026
    marca como faltantes documentos de un contrato que empieza en 2027.
    """
    forma = Forma(acc, mocker)
    rec = contrato(acc, inicio, fin)
    forma.recalcular(rec, con_docs())
    mocker.patch.object(acc, "ctr_empresa_activa_id", return_value=CLIENTE)
    mocker.patch.object(acc, "_ctr_contrato_visible", return_value=rec)
    mocker.patch.object(acc, "_ctr_find", side_effect=lambda _form, match=None, **k: [
        r for r in forma.rows.values() if _cumple({**r["answers"], forma.f["contrato_id"]: CONTRATO_ID}, match)])
    return sorted(x["periodo"]["clave"] for x in acc.list_cumplimiento(contrato_id=CONTRATO_ID, anio=anio))


@pytest.mark.unit
@pytest.mark.target("list_cumplimiento")
def test_la_matriz_de_2026_no_pide_un_contrato_que_empieza_en_2027(accesos_no_api, mocker):
    """Contrato firmado en diciembre que arranca en enero."""
    assert claves_de_la_matriz(accesos_no_api, mocker, "2027-01-01", "2027-12-31", 2026) == []


@pytest.mark.unit
@pytest.mark.target("list_cumplimiento")
def test_la_matriz_de_2027_si_pide_el_contrato_que_empieza_en_2027(accesos_no_api, mocker):
    """Mismo contrato, en su año: los 12 meses y el único."""
    claves = claves_de_la_matriz(accesos_no_api, mocker, "2027-01-01", "2027-12-31", 2027)
    assert claves == sorted([f"2027-{m:02d}" for m in range(1, 13)] + ["unico"])


@pytest.mark.unit
@pytest.mark.target("list_cumplimiento")
def test_la_matriz_pide_el_unico_de_un_contrato_que_cruza_de_anio(accesos_no_api, mocker):
    """Empezó en 2026 y sigue en 2027: su documento único se ve en 2026."""
    assert "unico" in claves_de_la_matriz(accesos_no_api, mocker, "2026-06-01", "2027-12-31", 2026)


# -------------------------------------------------- candado entre procesos

OTRO_PROCESO = """
import importlib.util, sys
spec = importlib.util.spec_from_file_location("c", sys.argv[1])
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
c = m.CandadoProcesos(sys.argv[2])
print(c.acquire(blocking=False))
"""


@pytest.mark.unit
@pytest.mark.target("post_recalcular_cumplimiento", "diaria_contratistas")
def test_el_candado_del_recalculo_vale_entre_workers():
    """
    Sanic corre 4 workers y cada uno es un proceso: con un candado de hilos, dos
    recálculos a la vez duplican filas. Mientras uno lo tiene, otro proceso no
    puede tomarlo; al soltarlo, sí.
    """
    from lkf_addons.accesos import candado_procesos

    def desde_otro_proceso():
        r = subprocess.run([sys.executable, "-c", OTRO_PROCESO, candado_procesos.__file__, "prueba_unitaria"],
                           capture_output=True, text=True, timeout=20)
        assert r.returncode == 0, r.stderr
        return r.stdout.strip() == "True"

    candado = candado_procesos.CandadoProcesos("prueba_unitaria")
    assert candado.acquire(blocking=False) is True
    try:
        assert candado.acquire(blocking=False) is False, "El mismo proceso lo tomó dos veces"
        assert desde_otro_proceso() is False, "Otro worker entró con el recálculo corriendo"
    finally:
        candado.release()
    assert desde_otro_proceso() is True, "El candado no se soltó"


@pytest.mark.unit
@pytest.mark.target("post_recalcular_cumplimiento", "diaria_contratistas")
def test_el_recalculo_y_las_diarias_usan_el_candado_entre_workers(accesos_no_api):
    """Que nadie regrese a un candado de hilos sin querer."""
    from lkf_addons.accesos import routes
    from lkf_addons.accesos.candado_procesos import CandadoProcesos

    assert isinstance(accesos_no_api.RECALCULO, CandadoProcesos)
    assert isinstance(routes._DIARIAS, CandadoProcesos)
    assert accesos_no_api.RECALCULO.ruta != routes._DIARIAS.ruta


# ------------------------------------------- Mi empresa: matriz y resumen


def mi_empresa(acc, mocker, filas, estados_docs=()):
    """La cuenta con esas filas del motor y un requerimiento "unico" por documento."""
    fq = acc.ctr_f["requerimientos_de_cumplimiento"]
    fd = acc.ctr_f["documentos_de_cumplimiento"]
    formas = {1: filas, 2: [{"_id": f"r{i}", "answers": {}} for i in range(max(1, len(estados_docs)))],
              3: [{"_id": f"d{i}", "estado": e, "answers": {fd["requerimiento_id"]: f"r{i}", fd["periodo_clave"]: "unico"}}
                  for i, e in enumerate(estados_docs) if e]}
    for nombre, n in (("CUMPLIMIENTO_FORM", 1), ("REQUERIMIENTOS_FORM", 2), ("DOCUMENTOS_FORM", 3)):
        mocker.patch.object(acc, nombre, n, create=True)
    mocker.patch.object(acc, "ctr_empresa_activa_id", return_value=CONTRATISTA)
    mocker.patch.object(acc, "_ctr_hoy", return_value=date(2026, 12, 23))
    mocker.patch.object(acc, "_cum_contratos_terminados", return_value=set())
    mocker.patch.object(acc, "_ctr_find", side_effect=lambda form, match=None, **k: [
        r for r in formas[form] if form != 1 or _cumple(r["answers"], match)])
    mocker.patch.object(acc, "req_out", side_effect=lambda r: {"id": r["_id"], "nombre": r["_id"], "requiere_acuse": False})
    mocker.patch.object(acc, "_cum_requerimiento", return_value={"periodicidad": "Única", "vigencia_modo": "Sin vencimiento"})
    mocker.patch.object(acc, "_doc_estatus", side_effect=lambda a: next(
        d["estado"] for d in formas[3] if d["answers"] is a))
    mocker.patch.object(acc, "doc_out", return_value={})
    return acc


def fila_motor(acc, req="r0", tipo="Empresa", estado="Por subir", inicio="2026-01-01", contrato_id=CONTRATO_ID):
    from lkf_addons.accesos.contratistas_contratos import opt

    f = acc.ctr_f["cumplimiento_de_requerimientos"]
    return {"_id": f"{req}{tipo}{estado}", "answers": {
        f["sujeto_empresa_id"]: CONTRATISTA, f["sujeto_tipo"]: opt(tipo), f["requerimiento_id"]: req,
        f["contrato_id"]: contrato_id, f["periodo_clave"]: "unico", f["estado"]: opt(estado),
        f["periodo_inicio"]: inicio, f["periodo_fin"]: f"{inicio[:4]}-12-31"}}


@pytest.mark.unit
@pytest.mark.target("get_cumplimiento_documental")
def test_mi_empresa_no_pide_en_2026_un_contrato_que_empieza_en_2027(accesos_no_api, mocker):
    """El mismo caso de la matriz del cliente, visto por el contratista."""
    acc = mi_empresa(accesos_no_api, mocker, [fila_motor(accesos_no_api, inicio="2027-01-01")])
    assert acc._cd_matriz(CONTRATISTA, 2026) == []
    assert [len(t["filas"]) for t in acc._cd_matriz(CONTRATISTA, 2027)] == [1]


@pytest.mark.unit
@pytest.mark.target("get_resumen_cumplimiento")
def test_el_resumen_junta_todo_y_dice_que_falta_para_el_100(accesos_no_api, mocker):
    """
    Dos documentos de la empresa (uno aceptado y otro por revisar) y dos requerimientos
    de empleados (uno cumplido): 2 de 4. Antes la pantalla decía 60 % y "Expediente
    completo" a la vez porque no sabía qué faltaba.
    """
    acc = accesos_no_api
    filas = [fila_motor(acc, "r0"), fila_motor(acc, "r1"),
             fila_motor(acc, "p0", "Persona", "Cumplido"), fila_motor(acc, "p1", "Persona", "Por subir")]
    r = mi_empresa(acc, mocker, filas, ["Aceptado", "Por revisar"]).get_resumen_cumplimiento()
    assert (r["total_pct"], r["por_revisar"], r["empleados_pendientes"], r["total_pendientes"]) == (50, 1, 1, 0)
