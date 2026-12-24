# coding: utf-8

"""Contratistas: un documento cubre a varios clientes.

El contratista dice una vez por cliente cuál de sus requerimientos cubre cada
uno que le piden; el documento se comparte solo con quien lo pide y viaja con
el requerimiento de ese cliente. Back: contratistas_equivalencias.py. Se
corren a mano (no están en test_unit_cases.py).
"""

import copy

import pytest

pytestmark = pytest.mark.back("sanic")

YO = "empresa-contratista"
# Cada cliente pide el INE con su propio registro; el sur pide además el aviso mensual.
NORTE, SUR = "cliente-norte", "cliente-sur"
INE_NORTE, INE_SUR, AVISO_SUR, INE_MIO = "ine-norte", "ine-sur", "aviso-sur", "ine-mio"
RELACION, CUMPLIMIENTO, DOCUMENTOS, CONTRATOS = 1, 2, 3, 4


@pytest.fixture
def yo(accesos_no_api, mocker):
    """El contratista con dos clientes que tienen a Ana en su contrato; nada sale de verdad."""
    acc = accesos_no_api
    acc.RELACIONES_FORM, acc.CUMPLIMIENTO_FORM, acc.DOCUMENTOS_FORM, acc.CONTRATOS_FORM = 1, 2, 3, 4
    fr, fcu, fc = (acc.ctr_f[k] for k in (
        "relaciones_entre_empresas", "cumplimiento_de_requerimientos", "contratos_de_servicio"))

    def relacion(cliente):
        return {"_id": f"rel-{cliente}", "answers": {
            fr["cliente_id"]: cliente, fr["cliente"]: cliente, fr["contratista_id"]: YO, fr["estatus"]: "activo"}}

    def pide(cliente, requerimiento, nombre, periodo="unico"):
        return {"_id": requerimiento + periodo, "answers": {
            fcu["relacion_id"]: f"rel-{cliente}", fcu["requerimiento_id"]: requerimiento,
            fcu["requerimiento"]: nombre, fcu["sujeto_tipo"]: "persona", fcu["periodo_clave"]: periodo}}

    acc.formas = {
        RELACION: [relacion(NORTE), relacion(SUR)],
        CUMPLIMIENTO: [pide(NORTE, INE_NORTE, "INE vigente"), pide(SUR, INE_SUR, "Identificación INE"),
                       pide(SUR, AVISO_SUR, "Aviso mensual", "2026-12")],
        DOCUMENTOS: [],
        CONTRATOS: [{"_id": f"con-{c}", "answers": {fc["relacion_id"]: f"rel-{c}",
                                                    fc["empleados"]: [{fc["empleado_id"]: "ana"}]}} for c in (NORTE, SUR)],
    }

    def buscar(form, match=None, one=False, **_k):
        simples = {k[len("answers."):]: v for k, v in (match or {}).items() if not isinstance(v, dict)}
        filas = [copy.deepcopy(r) for r in acc.formas[form]
                 if all(r["answers"].get(k) == v for k, v in simples.items())]
        return (filas[0] if filas else None) if one else filas

    def guardar(form, rid, answers, _accion):
        next(r for r in acc.formas[form] if r["_id"] == rid)["answers"] = answers

    mocker.patch.object(acc, "_ctr_find", side_effect=buscar)
    mocker.patch.object(acc, "_ctr_get", side_effect=lambda form, rid: next(
        (copy.deepcopy(r) for r in acc.formas[form] if r["_id"] == rid), None))
    mocker.patch.object(acc, "_ctr_patch", side_effect=guardar)
    mocker.patch.object(acc, "ctr_empresa_propia", return_value={"_id": YO})
    mocker.patch.object(acc, "ctr_empresa_activa_id", return_value=YO)
    mocker.patch.object(acc, "_doc_recalcular")
    mocker.patch.object(acc, "sync_conexion", return_value={"_id": "con"})
    acc.mandar = mocker.patch.object(acc, "sync_mandar_documentos")
    mocker.patch.object(acc, "_eqv_catalogo", return_value={
        INE_MIO: {"id": INE_MIO, "nombre": "INE", "codigo": "INE", "nivel": "Persona", "periodicidad": "Única"}})
    mocker.patch.object(acc, "LKFException", side_effect=lambda e: (_ for _ in ()).throw(Exception(e["msg"])))
    return acc


def con_documento(acc, requerimiento, decisiones=None, empleado="ana"):
    """Un documento mío; `decisiones`: {cliente: decisión} de con quién está compartido."""
    f = acc.ctr_f["documentos_de_cumplimiento"]
    decisiones = decisiones or {}
    a = {f["dueno_tipo"]: "persona", f["dueno_empresa_id"]: YO, f["dueno_empleado_id"]: empleado,
         f["requerimiento_id"]: requerimiento, f["requerimiento"]: requerimiento,
         f["compartido_con"]: [{f["compartido_con_id"]: c} for c in decisiones],
         f["aprobaciones"]: [{f["aprobacion_cliente_id"]: c, f["aprobacion_decision"]: d} for c, d in decisiones.items()],
         f["versiones"]: [{f["version_numero"]: 1}]}
    acc.formas[DOCUMENTOS].append({"_id": f"doc{len(acc.formas[DOCUMENTOS])}", "answers": a})
    return a


def decisiones(acc, n=0):
    """{cliente: decisión} del documento n. De más, un cliente ve lo que no pidió; de menos, le falta."""
    f = acc.ctr_f["documentos_de_cumplimiento"]
    a = acc.formas[DOCUMENTOS][n]["answers"]
    assert {x[f["compartido_con_id"]] for x in a[f["compartido_con"]]} == {
        x[f["aprobacion_cliente_id"]] for x in a[f["aprobaciones"]]}
    return {x[f["aprobacion_cliente_id"]]: x[f["aprobacion_decision"]] for x in a[f["aprobaciones"]]}


def requerimiento_que_recibe(acc, cliente, n=0):
    f = acc.ctr_f["documentos_de_cumplimiento"]
    return acc._eqv_answers_para(f"rel-{cliente}")(acc.formas[DOCUMENTOS][n]["answers"])[f["requerimiento_id"]]


@pytest.mark.unit
@pytest.mark.target("_eqv_clientes")
def test_un_documento_se_comparte_solo_con_quien_lo_pide(yo):
    """Antes se compartía con todos los clientes."""
    assert set(yo._eqv_clientes(con_documento(yo, INE_NORTE))) == {NORTE}
    assert yo._eqv_clientes(con_documento(yo, None)) == {}
    assert yo._eqv_clientes(con_documento(yo, INE_NORTE, empleado="no-esta-en-su-contrato")) == {}


@pytest.mark.unit
@pytest.mark.target("save_equivalencias")
def test_un_ine_cubre_a_los_dos_clientes(yo):
    """Lo aprobado por el primero se conserva; el segundo lo revisa por su cuenta."""
    con_documento(yo, INE_NORTE, {NORTE: "aprobado"})
    yo.save_equivalencias(f"rel-{SUR}", [{"requerimiento_id": INE_SUR, "mio_id": INE_NORTE}])

    assert decisiones(yo) == {NORTE: "aprobado", SUR: "pendiente"}
    yo.mandar.assert_called_once_with({f"rel-{SUR}": ["doc0"]})
    assert (requerimiento_que_recibe(yo, NORTE), requerimiento_que_recibe(yo, SUR)) == (INE_NORTE, INE_SUR)


@pytest.mark.unit
@pytest.mark.target("save_equivalencias")
def test_con_mi_catalogo_en_medio_tambien_cubre_a_los_dos(yo):
    """Norte y sur apuntan a mi INE: uno subido para el norte le sirve al sur."""
    con_documento(yo, INE_NORTE, {NORTE: "pendiente"})
    yo.save_equivalencias(f"rel-{NORTE}", [{"requerimiento_id": INE_NORTE, "mio_id": INE_MIO}])
    assert decisiones(yo) == {NORTE: "pendiente"}
    yo.save_equivalencias(f"rel-{SUR}", [{"requerimiento_id": INE_SUR, "mio_id": INE_MIO}])
    assert decisiones(yo) == {NORTE: "pendiente", SUR: "pendiente"}


@pytest.mark.unit
@pytest.mark.target("save_equivalencias")
def test_al_quitar_la_equivalencia_no_queda_aprobado(yo):
    """El cliente aprobó el INE como su requerimiento; sin equivalencia ya no lo cubre."""
    con_documento(yo, INE_NORTE, {NORTE: "aprobado"})
    yo.save_equivalencias(f"rel-{SUR}", [{"requerimiento_id": INE_SUR, "mio_id": INE_NORTE}])
    f = yo.ctr_f["documentos_de_cumplimiento"]
    for x in yo.formas[DOCUMENTOS][0]["answers"][f["aprobaciones"]]:
        x[f["aprobacion_decision"]] = "aprobado"
    yo.save_equivalencias(f"rel-{SUR}", [])
    assert decisiones(yo) == {NORTE: "aprobado", SUR: "pendiente"}


@pytest.mark.unit
@pytest.mark.target("save_equivalencias")
def test_no_se_puede_cubrir_un_mensual_con_uno_unico(yo):
    """El documento no trae el mes: el cliente lo seguiría viendo sin entregar."""
    with pytest.raises(Exception, match="mismo nivel y periodo"):
        yo.save_equivalencias(f"rel-{SUR}", [{"requerimiento_id": AVISO_SUR, "mio_id": INE_MIO}])


@pytest.mark.unit
@pytest.mark.target("save_equivalencias")
def test_solo_el_contratista_define_las_equivalencias(yo):
    """El cliente también ve la relación."""
    yo.ctr_empresa_activa_id.return_value = SUR
    with pytest.raises(Exception, match="define el contratista"):
        yo.save_equivalencias(f"rel-{SUR}", [])


@pytest.mark.unit
@pytest.mark.target("get_equivalencias")
def test_se_sugiere_por_nombre_lo_que_se_puede_cubrir(yo):
    """Solo sugiere: nada queda mapeado sin confirmar."""
    items = {x["requerimiento"]["id"]: x for x in yo.get_equivalencias(f"rel-{NORTE}")["items"]}
    assert set(items) == {INE_NORTE}
    assert items[INE_NORTE]["mio"] is None and items[INE_NORTE]["sugerido"]
    aviso = next(x for x in yo.get_equivalencias(f"rel-{SUR}")["items"] if x["requerimiento"]["id"] == AVISO_SUR)
    assert aviso["sugerido"] is None


@pytest.mark.unit
@pytest.mark.target("_eqv_compartir_relacion")
def test_lo_que_ya_tenia_se_comparte_cuando_el_cliente_lo_pide(yo):
    """Llega un contrato nuevo o se liga a Ana: no hay que volver a subirlo."""
    con_documento(yo, INE_SUR)
    assert yo._eqv_compartir_relacion(f"rel-{NORTE}") == []
    assert yo._eqv_compartir_relacion(f"rel-{SUR}") == ["doc0"]
    assert decisiones(yo) == {SUR: "pendiente"}
    assert yo._eqv_compartir_relacion(f"rel-{SUR}") == [], "La segunda vez no hay nada que mandar"


@pytest.mark.unit
@pytest.mark.target("_eqv_answers_para")
def test_un_cliente_no_se_entera_de_los_otros(yo):
    """Ni con quién más se compartió ni qué decidieron."""
    f = yo.ctr_f["documentos_de_cumplimiento"]
    a = con_documento(yo, INE_NORTE, {NORTE: "aprobado", SUR: "rechazado"})
    a[f["versiones"]][0].update({f["version_estatus"]: "rechazado", f["version_motivo_rechazo"]: "No se lee"})
    a[f["comentarios"]] = [{f["comentario_texto"]: "mío"}, {f["comentario_texto"]: "del sur", f["comentario_cliente_id"]: SUR}]
    a[f["contratos"]] = [{f["contratos_id"]: "con-" + SUR}, {f["contratos_id"]: "con-" + NORTE}]
    llega = yo._eqv_answers_para(f"rel-{NORTE}")(a)
    assert not [x for x in (SUR, "No se lee", "rechazado", "del sur") if x in str(llega)]
    assert "con-" + NORTE in str(llega) and "mío" in str(llega)
    assert len(a[f["aprobaciones"]]) == 2, "Lo mío no cambia"


@pytest.mark.unit
@pytest.mark.target("update_compartido_documento")
def test_lo_que_se_deja_de_compartir_a_mano_no_regresa_solo(yo, mocker):
    """El contratista se lo quitó al norte; ni un contrato nuevo ni el mapeo se lo devuelven."""
    mocker.patch.object(yo, "get_documento")
    mocker.patch.object(yo, "_doc_clientes", return_value={NORTE: NORTE, SUR: SUR})
    con_documento(yo, INE_NORTE, {NORTE: "pendiente"})
    yo.update_compartido_documento("doc0", [])
    assert yo._eqv_compartir_relacion(f"rel-{NORTE}") == []
    yo.save_equivalencias(f"rel-{NORTE}", [{"requerimiento_id": INE_NORTE, "mio_id": INE_MIO}])
    assert decisiones(yo) == {}
    yo.update_compartido_documento("doc0", [NORTE])
    assert decisiones(yo) == {NORTE: "pendiente"}


@pytest.mark.unit
@pytest.mark.target("save_equivalencias")
def test_no_se_juntan_dos_requerimientos_de_otro_cliente(yo):
    """Lo elegido para el sur dejaría un solo documento cubriendo dos cosas que el norte pide aparte."""
    fcu = yo.ctr_f["cumplimiento_de_requerimientos"]
    yo.formas[CUMPLIMIENTO].append({"_id": "x", "answers": {
        fcu["relacion_id"]: f"rel-{NORTE}", fcu["requerimiento_id"]: INE_SUR, fcu["requerimiento"]: "Licencia",
        fcu["sujeto_tipo"]: "persona", fcu["periodo_clave"]: "unico"}})
    with pytest.raises(Exception, match="mismo requerimiento"):
        yo.save_equivalencias(f"rel-{SUR}", [{"requerimiento_id": INE_SUR, "mio_id": INE_NORTE}])
