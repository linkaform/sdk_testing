# coding: utf-8

"""Contratistas: un documento cubre a varios clientes.

El contratista dice una vez por cliente cuál de sus requerimientos cubre cada
uno que le piden; el documento se comparte solo con quien lo pide y viaja con
el requerimiento de ese cliente. Back: contratistas_equivalencias.py. Se
corren a mano (no están en test_unit_cases.py).
"""

import copy
from datetime import datetime

import pytest
import simplejson

from .ayudas_documentos import REQ, con_requerimiento, lectura
from .test_unit_cases import hoy_fijo

pytestmark = pytest.mark.back("sanic")

YO = "empresa-contratista"
# Cada cliente pide el INE con su propio registro; el sur pide además el aviso mensual.
NORTE, SUR = "cliente-norte", "cliente-sur"
INE_NORTE, INE_SUR, AVISO_SUR, INE_MIO = "ine-norte", "ine-sur", "aviso-sur", "ine-mio"
RELACION, CUMPLIMIENTO, DOCUMENTOS, CONTRATOS = 1, 2, 3, 4


def valores(dato, ruta):
    """Lo que hay en `a.b.c`, entrando a los grupos repetitivos como Mongo."""
    if isinstance(dato, list):
        return [v for x in dato for v in valores(x, ruta)]
    if not ruta:
        return [dato]
    return valores(dato[ruta[0]], ruta[1:]) if isinstance(dato, dict) and ruta[0] in dato else []


def cumple(registro, match):
    """Filtro de Mongo en memoria. Un operador que no conoce truena: ignorarlo regresaba todo."""
    for campo, pide in match.items():
        if campo == "$and":
            ok = all(cumple(registro, m) for m in pide)
        elif campo == "$or":
            ok = any(cumple(registro, m) for m in pide)
        elif campo.startswith("$"):
            pytest.fail(f"La base simulada no conoce {campo}")
        else:
            hay = valores(registro, campo.split(".")) or [None]
            ops = pide if isinstance(pide, dict) and any(k.startswith("$") for k in pide) else {"$eq": pide}
            if set(ops) - {"$eq", "$in", "$ne", "$nin"}:
                pytest.fail(f"La base simulada no conoce {set(ops)}")
            ok = all((v in hay) if o == "$eq" else (v not in hay) if o == "$ne" else any(x in v for x in hay) == (o == "$in")
                     for o, v in ops.items())
        if not ok:
            return False
    return True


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
        acc.REQUERIMIENTOS_FORM: [{"_id": INE_MIO, "answers": {}}],
        CONTRATOS: [{"_id": f"con-{c}", "answers": {fc["relacion_id"]: f"rel-{c}", fc["cliente_id"]: c, fc["contratista_id"]: YO,
                                                    fc["empleados"]: [{fc["empleado_id"]: "ana"}]}} for c in (NORTE, SUR)],
    }

    def buscar(form, match=None, one=False, sort=None, **_k):
        filas = [copy.deepcopy(r) for r in acc.formas[form] if cumple(r, match or {})]
        for campo, sentido in reversed(sort or []):
            filas.sort(key=lambda r: r.get(campo) or "", reverse=sentido == -1)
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
    # La cola corre en el momento; si un paso falla, queda para repetirlo.
    mocker.patch.object(acc, "sync_yo", return_value=acc)
    mocker.patch.object(acc, "_sync_en_fondo", side_effect=lambda *pasos: [
        acc._sync_seguro(fn, *args, **kw) for fn, args, kw in pasos])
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
    assert INE_NORTE not in str(yo.doc_out(yo.formas[DOCUMENTOS][0], SUR)), "Es el requerimiento de otro cliente"
    assert yo.sync_compartir_relacion(f"rel-{SUR}") == [], "La segunda vez no hay nada que mandar"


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
@pytest.mark.target("sync_compartir_relacion")
def test_lo_que_ya_tenia_se_comparte_cuando_el_cliente_lo_pide(yo):
    """Llega un contrato nuevo o se liga a Ana: no hay que volver a subirlo."""
    con_documento(yo, INE_SUR)
    assert yo.sync_compartir_relacion(f"rel-{NORTE}") == []
    assert yo.sync_compartir_relacion(f"rel-{SUR}") == ["doc0"]
    assert decisiones(yo) == {SUR: "pendiente"}
    assert yo.sync_compartir_relacion(f"rel-{SUR}") == [], "La segunda vez no hay nada que mandar"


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
    assert yo.sync_compartir_relacion(f"rel-{NORTE}") == []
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


def subir(yo, mocker, **documento):
    """Alta de un documento de "ana"; regresa lo que se guardó."""
    from lkf_addons.accesos.contratistas_documentos import DocumentosMixin

    subido = {}
    yo.formas[yo.Employee.EMPLEADOS] = [{"_id": "ana", "answers": {yo.ctr_f["empleados"]["empresa_id"]: YO}}]
    mocker.patch.object(yo, "_ctr_empresa_ref", return_value={"razon_social": "Yo"})
    mocker.patch.object(yo, "_doc_siguiente_folio", return_value="D-1")
    mocker.patch.object(yo, "_ctr_autor", return_value="yo")
    mocker.patch.object(yo, "_doc_nombre_requerimiento", return_value="Aviso")
    mocker.patch.object(yo, "get_documento")
    mocker.patch.object(yo, "_ctr_post", side_effect=lambda form, a, accion: subido.update(a) or "nuevo")
    DocumentosMixin.upload_documento(yo, {
        "nombre": "Aviso", "archivo": {"name": "a.pdf", "file_url": "https://x/a.pdf"},
        "dueno": {"tipo": "Persona", "empleado_id": "ana"}, **documento})
    return subido


@pytest.mark.unit
@pytest.mark.target("upload_documento")
def test_un_mensual_se_comparte_al_subirlo(yo, mocker):
    """El periodo se ponía después de ver quién lo pide y no se compartía con nadie."""
    f = yo.ctr_f["documentos_de_cumplimiento"]
    yo._eqv_catalogo.return_value["aviso-mio"] = {
        "id": "aviso-mio", "nombre": "Aviso", "codigo": "", "nivel": "Persona", "periodicidad": "Mensual"}
    yo.save_equivalencias(f"rel-{SUR}", [{"requerimiento_id": AVISO_SUR, "mio_id": "aviso-mio"}])
    subido = subir(yo, mocker, requerimiento_id="aviso-mio", periodo={"clave": "2026-12"})
    assert [x[f["compartido_con_id"]] for x in subido[f["compartido_con"]]] == [SUR]
    assert yo._eqv_answers_para(f"rel-{SUR}")(subido)[f["requerimiento_id"]] == AVISO_SUR


@pytest.mark.unit
@pytest.mark.target("upload_documento", "_doc_poner_vencimiento")
def test_un_documento_nuevo_que_solo_trae_emision_sale_con_vencimiento(yo, mocker):
    """El alta y el reemplazo guardan por caminos distintos."""
    con_requerimiento(yo, mocker)
    subido = subir(yo, mocker, requerimiento_id=REQ, lectura_ia=lectura())
    f = yo.ctr_f["documentos_de_cumplimiento"]
    assert subido[f["vigencia_fin"]] == simplejson.loads(subido[f["lectura_ia"]])["vence_calculado"] == "2026-07-10"


def vence_para_sur(yo, vence, calculado):
    """El vencimiento que se le manda a SUR de un documento de NORTE. SUR pide su propio
    requerimiento, con otra vigencia. `calculado`: lo que se calculó al subirlo."""
    f = yo.ctr_f["documentos_de_cumplimiento"]
    a = con_documento(yo, INE_NORTE, {SUR: "pendiente"})
    a[f["compartido_con"]][0][f["compartido_con_requerimiento_id"]] = INE_SUR
    a.update({f["vigencia_fin"]: vence, f["lectura_ia"]: simplejson.dumps(lectura(vence_calculado=calculado))})
    return yo._eqv_answers_para(f"rel-{SUR}")(a).get(f["vigencia_fin"])


@pytest.mark.unit
@pytest.mark.target("_eqv_answers_para")
def test_no_se_manda_el_vencimiento_calculado_con_otro_requerimiento(yo):
    """SUR pide otra vigencia y lo calcula él. Si falla, uno permanente allá bloquea al empleado. Aquí
    ya no importa la vigencia de hoy: cambiarla regresaba a Pendiente lo que SUR aprobó."""
    assert vence_para_sur(yo, "2026-07-10", "2026-07-10") is None


@pytest.mark.unit
@pytest.mark.target("_eqv_answers_para")
def test_el_vencimiento_capturado_si_se_manda(yo):
    """Es del documento, no del requerimiento."""
    assert vence_para_sur(yo, "2028-01-15", None) == "2028-01-15"


@pytest.mark.unit
@pytest.mark.target("subir_acuse")
def test_el_vencimiento_de_un_acuse_queda_marcado_como_calculado(yo, mocker):
    """Sin la marca viajaría a otro cliente con la vigencia de este."""
    mocker.patch.object(yo, "_doc_requiere_forma")
    mocker.patch.object(yo, "_cd_req_periodo", return_value=(
        {"id": REQ, "nombre": "Constancia", "vigencia": {"n": 30, "unidad": "días"}}, {"periodicidad": None}, {"clave": "unico"}))
    mocker.patch.object(yo, "_cd_contexto", return_value=(None, {}, None))
    sube = mocker.patch.object(yo, "upload_documento")
    yo.subir_acuse({"fecha": "2026-06-10", "lectura_ia": lectura()})
    datos = sube.call_args[0][0]
    assert datos["vigencia_fin"] == datos["lectura_ia"]["vence_calculado"] == "2026-07-10"


@pytest.mark.unit
@pytest.mark.target("save_equivalencias")
def test_un_mapeo_en_cadena_se_puede_volver_a_guardar(yo):
    """La pantalla manda la lista completa: lo ya guardado salía como inexistente."""
    norte = [{"requerimiento_id": INE_NORTE, "mio_id": INE_SUR}]
    yo.save_equivalencias(f"rel-{NORTE}", norte)
    yo.save_equivalencias(f"rel-{SUR}", [{"requerimiento_id": INE_SUR, "mio_id": INE_MIO}])
    items = yo.save_equivalencias(f"rel-{NORTE}", norte)["items"]
    assert [x["mio"] for x in items] == [{"id": INE_MIO, "nombre": "INE"}]


@pytest.mark.unit
@pytest.mark.target("sync_compartir_relacion")
def test_un_documento_que_falla_no_detiene_a_los_demas(yo):
    """LinkaForm respondió 502 en el segundo; se manda al repetir."""
    for _ in range(3):
        con_documento(yo, INE_NORTE, {NORTE: "aprobado"})
    guardar, veces = yo._ctr_patch.side_effect, []

    def falla_en_doc1(form, rid, answers, accion):
        if rid == "doc1" and not veces:
            veces.append(rid)
            raise Exception("502")
        return guardar(form, rid, answers, accion)

    yo._ctr_patch.side_effect = falla_en_doc1
    yo.save_equivalencias(f"rel-{SUR}", [{"requerimiento_id": INE_SUR, "mio_id": INE_NORTE}])
    yo.sync_compartir_relacion(f"rel-{SUR}")
    assert [c.args[0] for c in yo.mandar.call_args_list] == [{f"rel-{SUR}": ["doc0", "doc2"]}, {f"rel-{SUR}": ["doc1"]}]
    assert decisiones(yo, 1) == {NORTE: "aprobado", SUR: "pendiente"}


@pytest.mark.unit
@pytest.mark.target("_eqv_answers_para")
def test_si_el_cliente_deja_de_pedirlo_conserva_su_requerimiento(yo):
    """Se canceló el contrato: un comentario nuevo le cambiaba el requerimiento y perdía la aprobación."""
    con_documento(yo, INE_NORTE, {NORTE: "aprobado"})
    yo.save_equivalencias(f"rel-{SUR}", [{"requerimiento_id": INE_SUR, "mio_id": INE_NORTE}])
    yo.formas[CUMPLIMIENTO] = [r for r in yo.formas[CUMPLIMIENTO] if r["_id"] != INE_SUR + "unico"]
    assert yo.sync_compartir_relacion(f"rel-{SUR}") == []
    assert requerimiento_que_recibe(yo, SUR) == INE_SUR


@pytest.mark.unit
@pytest.mark.target("doc_out")
def test_un_cliente_de_mi_misma_cuenta_tampoco_ve_a_los_otros(yo):
    """Lee el mismo registro, sin pasar por la sincronización."""
    f = yo.ctr_f["documentos_de_cumplimiento"]
    a = con_documento(yo, INE_NORTE, {NORTE: "rechazado", SUR: "pendiente"})
    a[f["aprobaciones"]][0][f["aprobacion_motivo"]] = "No se lee"
    a[f["versiones"]][0].update({f["version_estatus"]: "rechazado", f["version_motivo_rechazo"]: "No se lee"})
    assert not [x for x in (NORTE, "No se lee", "Rechazado") if x in str(yo.doc_out({"_id": "d", "answers": a}, SUR))]
    assert "No se lee" in str(yo.doc_out({"_id": "d", "answers": a}, NORTE))


@pytest.mark.unit
@pytest.mark.target("_doc_sellar_comentarios")
def test_los_comentarios_viejos_no_le_llegan_a_un_cliente_nuevo(yo):
    """No dicen quién los escribió: se quedan con el cliente que ya los veía."""
    f = yo.ctr_f["documentos_de_cumplimiento"]
    con_documento(yo, INE_NORTE, {NORTE: "aprobado"})[f["comentarios"]] = [{f["comentario_texto"]: "del norte"}]
    yo.save_equivalencias(f"rel-{SUR}", [{"requerimiento_id": INE_SUR, "mio_id": INE_NORTE}])
    a = yo.formas[DOCUMENTOS][0]["answers"]
    assert "del norte" not in str(yo._eqv_answers_para(f"rel-{SUR}")(a))
    assert "del norte" in str(yo._eqv_answers_para(f"rel-{NORTE}")(a))


@pytest.mark.unit
@pytest.mark.target("_sync_in_decision_documento")
def test_no_se_acepta_una_decision_de_otro_requerimiento(yo):
    """El cliente aprobó mientras el contratista cambiaba el mapeo."""
    con_documento(yo, INE_NORTE, {NORTE: "pendiente"})
    with pytest.raises(Exception, match="otro requerimiento"):
        yo._sync_in_decision_documento(yo, f"rel-{NORTE}", {"documento_id": "doc0", "version": 1, "requerimiento": INE_SUR})
    assert decisiones(yo) == {NORTE: "pendiente"}


@pytest.mark.unit
@pytest.mark.target("update_compartido_documento", "_doc_vista_cliente")
def test_al_cambiar_de_cliente_el_nuevo_no_ve_lo_del_anterior(yo, mocker):
    """Se le quita al norte y después se comparte con el sur: ya no hay nadie con quien compararlo."""
    f = yo.ctr_f["documentos_de_cumplimiento"]
    mocker.patch.object(yo, "get_documento")
    mocker.patch.object(yo, "_doc_clientes", return_value={NORTE: NORTE, SUR: SUR})
    a = con_documento(yo, INE_NORTE, {NORTE: "rechazado"})
    a[f["comentarios"]] = [{f["comentario_texto"]: "del norte"}]
    a[f["versiones"]][0][f["version_motivo_rechazo"]] = "No se lee"
    yo.update_compartido_documento("doc0", [])
    yo.update_compartido_documento("doc0", [SUR])
    sale = str(yo.doc_out(yo.formas[DOCUMENTOS][0], SUR))
    assert "del norte" not in sale and "No se lee" not in sale


@pytest.mark.unit
@pytest.mark.target("list_documentos")
def test_un_cliente_no_encuentra_por_el_requerimiento_de_otro(yo):
    """Buscarlo le confirmaría qué pide el otro cliente."""
    con_documento(yo, INE_NORTE, {NORTE: "pendiente"})
    yo.save_equivalencias(f"rel-{SUR}", [{"requerimiento_id": INE_SUR, "mio_id": INE_NORTE}])
    yo.ctr_empresa_activa_id.return_value = SUR
    assert yo.list_documentos(search=INE_NORTE)["total"] == yo.list_documentos(requerimiento_id=INE_NORTE)["total"] == 0
    assert yo.list_documentos(requerimiento_id=INE_SUR)["total"] == 1


@pytest.mark.unit
@pytest.mark.target("_doc_sellar_comentarios")
def test_un_hilo_viejo_que_nadie_veia_se_queda_con_el_dueno(yo):
    """Pudo escribirlo un cliente al que ya se le había quitado."""
    f = yo.ctr_f["documentos_de_cumplimiento"]
    con_documento(yo, INE_NORTE)[f["comentarios"]] = [{f["comentario_texto"]: "de alguien"}]
    yo.sync_compartir_relacion(f"rel-{NORTE}")
    a = yo.formas[DOCUMENTOS][0]
    assert decisiones(yo) == {NORTE: "pendiente"}
    assert "de alguien" not in str(yo.doc_out(a, NORTE)) and "de alguien" in str(yo.doc_out(a, YO))


@pytest.mark.unit
@pytest.mark.target("_cum_compartir_nuevas")
def test_lo_asignado_a_la_relacion_se_comparte_si_ya_lo_tengo(yo, mocker):
    """Un cliente de la misma cuenta asigna un requerimiento sin contrato de por medio."""
    fcu = yo.ctr_f["cumplimiento_de_requerimientos"]
    yo.sync_conexion.return_value = None
    con_documento(yo, "licencia")
    mocker.patch.object(yo, "_cum_filas_relacion", return_value=[])

    def nueva_fila(*_a):
        yo.formas[CUMPLIMIENTO].append({"_id": "n", "answers": {
            fcu["relacion_id"]: f"rel-{NORTE}", fcu["requerimiento_id"]: "licencia", fcu["requerimiento"]: "Licencia",
            fcu["sujeto_tipo"]: "persona", fcu["periodo_clave"]: "unico"}})
        return {"creadas": 1, "estados": []}

    mocker.patch.object(yo, "_cum_sincronizar", side_effect=nueva_fila)
    yo.recalcular_relacion(f"rel-{NORTE}", solo_filas=True)
    assert decisiones(yo) == {NORTE: "pendiente"}


@pytest.mark.unit
@pytest.mark.target("_sync_in_decision_documento")
def test_al_cliente_se_le_contesta_solo_su_estatus(yo):
    """El sur ya lo rechazó; al norte se le contestaba Rechazado."""
    f = yo.ctr_f["documentos_de_cumplimiento"]
    con_documento(yo, INE_NORTE, {NORTE: "pendiente", SUR: "rechazado"})
    res = yo._sync_in_decision_documento(yo, f"rel-{NORTE}", {
        "documento_id": "doc0", "version": 1, "aprobacion": {f["aprobacion_decision"]: "aprobado"}})
    assert res["estatus"] == "Aceptado"


@pytest.mark.unit
@pytest.mark.target("list_documentos_empleado")
def test_un_cliente_no_ve_en_el_empleado_lo_que_no_se_le_compartio(yo):
    """Antes casi todo se compartía con todos; ahora lo normal es que no."""
    f = yo.ctr_f["documentos_de_cumplimiento"]
    con_documento(yo, None)[f["archivo"]] = [{"file_name": "privado.pdf", "file_url": "https://x/privado.pdf"}]
    yo.formas[yo.Employee.EMPLEADOS] = [{"_id": "ana", "answers": {yo.ctr_f["empleados"]["empresa_id"]: YO}}]
    yo.ctr_empresa_activa_id.return_value = NORTE
    assert "privado.pdf" not in str(yo.list_documentos_empleado("ana"))
    yo.ctr_empresa_activa_id.return_value = YO
    assert "privado.pdf" in str(yo.list_documentos_empleado("ana"))


@pytest.mark.unit
@pytest.mark.target("_sync_in_decision_documento")
def test_lo_que_el_cliente_vio_sin_requerimiento_no_aprueba_el_suyo(yo, mocker):
    """Se quitó la equivalencia y se volvió a poner, y el envío sigue en la cola."""
    f = yo.ctr_f["documentos_de_cumplimiento"]
    pares = [{"requerimiento_id": INE_SUR, "mio_id": INE_NORTE}]
    con_documento(yo, INE_NORTE, {NORTE: "aprobado"})
    yo.save_equivalencias(f"rel-{SUR}", pares)
    yo.save_equivalencias(f"rel-{SUR}", [])
    alla = yo._eqv_answers_para(f"rel-{SUR}")(yo.formas[DOCUMENTOS][0]["answers"]).get(f["requerimiento_id"]) or ""
    assert alla == ""
    yo.save_equivalencias(f"rel-{SUR}", pares)
    with pytest.raises(Exception, match="requerimiento"):
        yo._sync_in_decision_documento(yo, f"rel-{SUR}", {
            "documento_id": "doc0", "version": 1, "requerimiento": alla,
            "aprobacion": {f["aprobacion_decision"]: "aprobado"}})
    assert decisiones(yo)[SUR] == "pendiente"
    # El cuadre de la noche lo vuelve a mandar.
    mocker.patch.object(yo, "cr", mocker.Mock(**{"find.return_value": []}))
    mocker.patch.object(yo, "_sync_sujetos_en_contrato", return_value=lambda a: True)
    mocker.patch.object(yo, "_ctr_find", return_value=yo.formas[DOCUMENTOS])
    mocker.patch("lkf_addons.accesos.contratistas_sync.threading.Thread")
    res = yo._sync_in_cuadrar_documentos(yo, f"rel-{SUR}", {"documentos": [
        {"id": "doc0", "versiones": 1, "decision": "Pendiente", "fecha": "", "requerimiento": alla, "comentarios": []}]})
    assert res["enviando"] == 1


@pytest.mark.unit
@pytest.mark.target("list_documentos")
def test_un_cliente_no_ve_en_la_lista_lo_que_no_se_le_compartio(yo):
    """La lista solo trae lo propio y lo compartido."""
    con_documento(yo, INE_NORTE, {NORTE: "pendiente"})
    con_documento(yo, INE_SUR, {SUR: "pendiente"})
    assert yo.list_documentos()["total"] == 2
    yo.ctr_empresa_activa_id.return_value = SUR
    assert [d["id"] for d in yo.list_documentos()["items"]] == ["doc1"]


def con_tres_ine(acc):
    """Tres INE; de la subida más reciente a la más vieja son doc1, doc0, doc2. Se editaron
    después en el orden contrario: comentar o compartir no las hace más nuevas."""
    f = acc.ctr_f["documentos_de_cumplimiento"]
    for subidas, editada in ((["2026-02-01"], "2026-05-02"), (["2025-12-01", "2026-03-01"], "2026-05-01"),
                             (["2026-01-01"], "2026-05-03")):
        con_documento(acc, INE_NORTE)[f["versiones"]] = [
            {f["version_numero"]: n, f["version_fecha"]: f"{dia} 10:00:00"} for n, dia in enumerate(subidas, 1)]
        acc.formas[DOCUMENTOS][-1].update(created_at=datetime(2025, 12, 1), updated_at=datetime.fromisoformat(editada))


@pytest.mark.unit
@pytest.mark.target("list_documentos")
def test_la_lista_de_documentos_va_de_la_subida_mas_nueva_a_la_mas_vieja(yo):
    """La caseta enseña el primero de cada requerimiento: en otro orden, el guardia ve la INE vencida."""
    con_tres_ine(yo)
    assert [d["id"] for d in yo.list_documentos()["items"]] == ["doc1", "doc0", "doc2"]


@pytest.mark.unit
@pytest.mark.target("_cum_documentos")
def test_el_cumplimiento_revisa_de_la_subida_mas_nueva_a_la_mas_vieja(yo):
    """Con la vencida primero, la caseta no deja entrar a quien ya subió la vigente."""
    con_tres_ine(yo)
    assert [d["_id"] for d in yo._cum_documentos(YO, {})] == ["doc1", "doc0", "doc2"]


@pytest.mark.unit
@pytest.mark.target("_doc_recientes")
def test_un_documento_sin_fecha_de_subida_usa_la_de_creacion(yo):
    """Hay documentos cuya versión no trae fecha, o sin versiones."""
    con_tres_ine(yo)
    con_documento(yo, INE_NORTE)
    con_documento(yo, INE_NORTE).pop(yo.ctr_f["documentos_de_cumplimiento"]["versiones"])
    yo.formas[DOCUMENTOS][3]["created_at"] = datetime(2026, 2, 15)
    yo.formas[DOCUMENTOS][4]["created_at"] = datetime(2026, 1, 15)
    assert [d["_id"] for d in yo._doc_recientes(yo.formas[DOCUMENTOS])] == ["doc1", "doc3", "doc0", "doc4", "doc2"]


@pytest.mark.unit
@pytest.mark.target("_doc_recientes")
def test_lo_recien_subido_cuenta_para_quien_lo_lee_en_otra_zona_horaria(yo, mocker):
    """doc1 se subió a las 10 y en Tijuana son las 8:10. Si falla, la caseta usa el vencido unas horas."""
    con_tres_ine(yo)
    mocker.patch.object(yo, "_doc_ahora", return_value="2026-03-01 08:10:00")
    assert [d["_id"] for d in yo._doc_recientes(yo.formas[DOCUMENTOS])] == ["doc1", "doc0", "doc2"]


@pytest.mark.unit
@pytest.mark.target("_doc_recientes")
def test_una_fecha_de_subida_futura_no_pone_primero_al_documento(yo):
    """Pudo guardarse antes de revisar las que llegan de otra cuenta: cuenta la de creación."""
    f = yo.ctr_f["documentos_de_cumplimiento"]
    con_tres_ine(yo)
    con_documento(yo, INE_NORTE)[f["versiones"]] = [{f["version_fecha"]: "2999-01-01 00:00:00"}]
    yo.formas[DOCUMENTOS][-1]["created_at"] = datetime(2026, 1, 15)
    assert [d["_id"] for d in yo._doc_recientes(yo.formas[DOCUMENTOS])] == ["doc1", "doc0", "doc3", "doc2"]


@pytest.mark.unit
@pytest.mark.target("_doc_recientes")
def test_dos_subidos_en_el_mismo_segundo_van_por_creacion(yo):
    """Si decidiera la última edición, comentar el viejo lo pondría primero."""
    f = yo.ctr_f["documentos_de_cumplimiento"]
    for creado, editado in ((1, 9), (2, 3)):
        con_documento(yo, INE_NORTE)[f["versiones"]] = [{f["version_fecha"]: "2026-02-01 10:00:00"}]
        yo.formas[DOCUMENTOS][-1].update(created_at=datetime(2026, 2, creado), updated_at=datetime(2026, 2, editado))
    assert [d["_id"] for d in yo._doc_recientes(yo.formas[DOCUMENTOS])] == ["doc1", "doc0"]


@pytest.mark.unit
@pytest.mark.target("_cum_documentos", "_cum_estado")
def test_comentar_la_ine_vencida_no_quita_la_vigente(yo, mocker):
    """La vencida se editó al último. Si falla, la caseta detiene a quien está al día."""
    f = yo.ctr_f["documentos_de_cumplimiento"]
    hoy_fijo(yo, mocker)
    for vence, subida, editada in (("2026-01-31", "2025-01-31", 9), ("2027-01-31", "2026-01-31", 1)):
        con_documento(yo, INE_NORTE, {NORTE: "aprobado"}).update({
            f["vigencia_fin"]: vence, f["versiones"]: [{f["version_fecha"]: f"{subida} 10:00:00"}]})
        yo.formas[DOCUMENTOS][-1]["updated_at"] = datetime(2026, 6, editada)
    fila = {"requerimiento": {"id": INE_NORTE}, "sujeto": {"tipo": "Persona", "empresa": {"id": YO}, "empleado": {"id": "ana"}},
            "periodo": {"clave": "unico", "inicio": "2026-01-01", "fin": "2026-12-31", "vence": "2026-01-01"}}
    estado, doc = yo._cum_estado(fila, NORTE, {})
    assert (estado, doc["_id"]) == ("Cumplido", "doc1")
