# coding: utf-8

"""Contratistas: el cliente configura qué revisa la IA en cada documento
(criterios + "Prompt para la IA") y lo prueba antes de guardar. Back:
contratistas_requerimientos.py (save_revision_ia, prompt_ia),
contratistas_documentos_ia.py (analizar_documento) y
contratistas_documentos.py (doc_auto_decision, probar_revision_ia).

Regla: el prompt se suma al nuestro, no lo reemplaza. Un criterio que no se
cumple rechaza; algo que solo está en el prompt deja el documento por revisar.
El contratista no ve el prompt ni lo que la IA contesta de él.
"""

import pytest

from .test_unit_cases import hoy_fijo, mensaje

pytestmark = pytest.mark.back("sanic")

REQ = "6900000000000000000000a1"
ARCHIVO = {"name": "poliza.jpg", "file_url": "https://x/poliza.jpg"}
PROMPT_IA = 'Acepta {provisional} si trae "sello" y menos de 60 días'
RESPUESTA = {"legible": True, "confianza": 90, "requerimiento": {"id": REQ, "confianza": 95},
             "propietario": {"id": None}, "campos": {"rfc": "OTRO010101AB1", "vigencia_fin": "2099-01-01"},
             "criterios": [{"cumple": True, "motivo": "ok"}], "indicaciones": {"cumple": False, "motivo": "no trae sello"}}


def opt(valor):
    from lkf_addons.accesos.contratistas_contratos import opt as _opt
    return _opt(valor)


@pytest.fixture
def cuenta(accesos_no_api, mocker):
    """Cuenta del cliente con un requerimiento guardado y la IA simulada."""
    acc = accesos_no_api
    hoy_fijo(acc, mocker)
    f = acc.ctr_f["requerimientos_de_cumplimiento"]
    acc.guardado = {"_id": REQ, "answers": {
        f["nombre"]: "Póliza", f["ambito"]: opt("Empresa"), f["tipo"]: opt("Documento"), f["estatus"]: opt("Activo"),
        f["descripcion"]: "RC", f["criterios"]: [{f["criterio"]: "Está pagada"}], f["prompt_ia"]: PROMPT_IA}}
    for forma in ("REQUERIMIENTOS_FORM", "EMPRESAS_FORM"):
        mocker.patch.object(acc, forma, 9200, create=True)
    mocker.patch.object(acc, "ai", object(), create=True)
    mocker.patch.object(acc, "ctr_empresa_propia", return_value={"_id": "cli1", "answers": {}})
    acc.activa = mocker.patch.object(acc, "ctr_empresa_activa_id", return_value="cli1")
    mocker.patch.object(acc, "_ctr_get", side_effect=lambda form, i: acc.guardado if str(i) == REQ else None)
    mocker.patch.object(acc, "_ctr_find", side_effect=lambda form, *a, **k: [acc.guardado])
    mocker.patch.object(acc, "cr", mocker.Mock(**{"count_documents.return_value": 1}))
    mocker.patch.object(acc, "_dia_empresa", return_value={"id": "cli1", "razon_social": "Cli", "rfc": "CLI010101AB1", "nrps": []})
    mocker.patch.object(acc, "_dia_empleados", return_value=[])
    mocker.patch.object(acc, "_dia_duplicado", return_value=None)
    mocker.patch.object(acc, "_req_nombre_libre")
    mocker.patch.object(acc, "_req_recalcular")
    acc.llamar = mocker.patch.object(acc, "_dia_llamar", return_value=RESPUESTA)
    acc.patch = mocker.patch.object(acc, "_ctr_patch")
    acc.post = mocker.patch.object(acc, "_ctr_post", return_value=REQ)
    return acc


def entrada(**extra):
    return {"nombre": "Póliza", "tipo": "Documento", "ambito": "Empresa", "criterios": ["Está pagada"], **extra}


@pytest.mark.unit
@pytest.mark.target("analizar_documento")
def test_el_prompt_del_cliente_se_suma_al_relee_su_cuenta(cuenta):
    """Va tal cual, con llaves y comillas, sin quitar el formato que esperamos.
    Si falla, la IA ignora lo que pidió el cliente o su respuesta llega rota."""
    out = cuenta.analizar_documento(ARCHIVO, REQ, empresa_id="ctr1")
    prompt = cuenta.llamar.call_args.args[1]
    assert f"<indicaciones>\n{PROMPT_IA}\n</indicaciones>" in prompt
    assert '"indicaciones": {"exige": true si' in prompt and '"extraccion": {' in prompt
    assert f"Hoy es {cuenta._ctr_hoy().isoformat()}." in prompt
    assert out["indicaciones"] == {"exige": True, "cumple": False, "motivo": "no trae sello"}


@pytest.mark.unit
@pytest.mark.target("analizar_documento")
def test_el_contratista_no_recibe_lo_que_dice_el_prompt(cuenta):
    """Al subir su documento no se usa el prompt: le mostraría lo que el cliente busca."""
    out = cuenta.analizar_documento(ARCHIVO, REQ)
    assert "sello" not in cuenta.llamar.call_args.args[1] and "indicaciones" not in out


@pytest.mark.unit
@pytest.mark.target("analizar_documento")
def test_sin_configurar_la_ia_recibe_lo_mismo_que_antes(cuenta):
    """Sin criterios ni prompt no se agrega nada. Si falla, cambian las
    decisiones de documentos que nadie configuró."""
    f = cuenta.ctr_f["requerimientos_de_cumplimiento"]
    cuenta.guardado["answers"].update({f["criterios"]: [], f["prompt_ia"]: ""})
    out = cuenta.analizar_documento(ARCHIVO, REQ, empresa_id="ctr1")
    prompt = cuenta.llamar.call_args.args[1]
    assert "Hoy es" not in prompt and "indicaciones" not in prompt.lower() and "indicaciones" not in out
    assert "si no hay criterios),\n  \"propietario\"" in prompt


@pytest.mark.unit
@pytest.mark.target("analizar_documento")
def test_con_criterios_y_sin_prompt_no_se_piden_indicaciones(cuenta):
    cuenta.guardado["answers"].pop(cuenta.ctr_f["requerimientos_de_cumplimiento"]["prompt_ia"])
    out = cuenta.analizar_documento(ARCHIVO, REQ, empresa_id="ctr1")
    prompt = cuenta.llamar.call_args.args[1]
    assert "Hoy es" in prompt and '"indicaciones"' not in prompt and "indicaciones" not in out


@pytest.mark.unit
@pytest.mark.target("doc_out")
@pytest.mark.parametrize("empresa, decision, se_ve", [
    ("cli1", "Pendiente", True), ("ctr1", "Pendiente", False), (None, "Pendiente", False), ("ctr1", "Rechazado", True)])
def test_la_nota_de_un_pendiente_solo_la_ve_su_cliente(cuenta, empresa, decision, se_ve):
    """La nota puede citar el prompt. El motivo de un rechazo sí le llega al contratista."""
    f = cuenta.ctr_f["documentos_de_cumplimiento"]
    rec = {"_id": "d1", "answers": {f["aprobaciones"]: [{
        f["aprobacion_cliente_id"]: "cli1", f["aprobacion_decision"]: opt(decision), f["aprobacion_motivo"]: "no trae sello"}]}}
    assert ("motivo" in cuenta.doc_out(rec, empresa)["aprobaciones"][0]) is se_ve


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
@pytest.mark.parametrize("exige, cumple, criterio, decision, motivo", [
    (True, False, True, "Pendiente", "Indicaciones del cliente: no trae sello."),
    (True, None, True, "Pendiente", "No se pudieron confirmar las indicaciones del cliente: no trae sello."),
    (False, None, True, "Aprobado", ""),
    (True, True, True, "Aprobado", ""),
    (True, False, False, "Rechazado", "No cumple: Está pagada"),
    (True, None, False, "Rechazado", "No cumple: Está pagada"),
    (True, False, None, "Pendiente", "No se pudo confirmar: Está pagada. Indicaciones del cliente: no trae sello."),
])
def test_el_prompt_no_rechaza_solo_los_criterios_si(exige, cumple, criterio, decision, motivo):
    """Paco (12-23): lo que solo está en el prompt queda por revisar. Si falla,
    un texto ambiguo rechaza documentos buenos."""
    from lkf_addons.accesos.contratistas_documentos import doc_auto_decision

    lectura = {"legible": True, "confianza": 90, "mapeo": {"id": REQ, "confianza": 95},
               "propietario": {"id": "ctr1", "confianza": 95}, "campos": {}, "alertas": [],
               "criterios": [{"texto": "Está pagada", "cumple": criterio, "motivo": ""}],
               "indicaciones": {"exige": exige, "cumple": cumple, "motivo": "no trae sello"}}
    res = doc_auto_decision(lectura, 85, "2026-06-15", None, REQ, "ctr1")
    assert res[0] == decision and motivo in res[1]


@pytest.mark.unit
@pytest.mark.target("save_revision_ia")
def test_guardar_cambia_solo_criterios_y_prompt(cuenta):
    """El patch reemplaza el registro: si falla, se borra el resto del requerimiento."""
    f = cuenta.ctr_f["requerimientos_de_cumplimiento"]
    antes = dict(cuenta.guardado["answers"])
    cuenta.save_revision_ia(REQ, ["Indica la suma asegurada", "  "], "  Nuevo  ")
    assert cuenta.patch.call_args.args[2] == {
        **antes, f["criterios"]: [{f["criterio"]: "Indica la suma asegurada"}], f["prompt_ia"]: "Nuevo"}
    assert cuenta.guardado["answers"] == antes
    cuenta._req_recalcular.assert_not_called()

    cuenta.save_revision_ia(REQ, [], "")
    assert f["prompt_ia"] not in cuenta.patch.call_args.args[2]

    with pytest.raises(Exception) as exc:
        cuenta.save_revision_ia(REQ, [], "x" * 2001)
    assert "2000" in mensaje(exc)

    antes_tipo = cuenta.guardado["answers"][f["tipo"]]
    cuenta.guardado["answers"][f["tipo"]] = opt("Examen")
    with pytest.raises(Exception) as exc:
        cuenta.save_revision_ia(REQ, [], "x")
    assert "tipo Documento" in mensaje(exc)
    cuenta.guardado["answers"][f["tipo"]] = antes_tipo


@pytest.mark.unit
@pytest.mark.target("save_requerimiento")
@pytest.mark.parametrize("extra, queda", [
    ({}, PROMPT_IA),                    # front anterior: no manda la llave
    ({"prompt_ia": "Otro"}, "Otro"),
    ({"prompt_ia": ""}, None),
])
def test_editar_el_requerimiento_conserva_el_prompt_si_no_viene(cuenta, extra, queda):
    f = cuenta.ctr_f["requerimientos_de_cumplimiento"]
    cuenta.save_requerimiento(entrada(**extra), REQ)
    assert cuenta.patch.call_args.args[2].get(f["prompt_ia"]) == queda


@pytest.mark.unit
@pytest.mark.target("save_requerimiento")
def test_un_requerimiento_nuevo_nace_con_su_prompt(cuenta):
    """Paco (12-23): la configuración de IA también va al crear el requerimiento."""
    f = cuenta.ctr_f["requerimientos_de_cumplimiento"]
    cuenta.save_requerimiento(entrada(prompt_ia="Busca el sello"))
    assert cuenta.post.call_args.args[1][f["prompt_ia"]] == "Busca el sello"


@pytest.mark.unit
@pytest.mark.target("probar_revision_ia")
def test_probar_usa_lo_de_la_pantalla_y_no_escribe(cuenta):
    """Usa los criterios y el prompt sin guardar, no revisa dueño ni RFC (no hay
    contratista elegido) y no toca registros."""
    res = cuenta.probar_revision_ia(ARCHIVO, ["Indica la suma"], "Sin guardar", REQ)
    prompt = cuenta.llamar.call_args.args[1]
    assert "1. Indica la suma" in prompt and "Sin guardar" in prompt and "Está pagada" not in prompt
    assert prompt.count(REQ) == 2  # una vez en la lista y una como esperado
    assert res["analisis"]["alertas"] == []
    assert (res["decision"], res["motivo"]) == ("Pendiente", "Indicaciones del cliente: no trae sello.")
    assert (res["umbral"], res["umbral_guardado"]) == (85, False)
    cuenta.patch.assert_not_called()
    cuenta.post.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("probar_revision_ia")
def test_se_puede_probar_un_requerimiento_que_aun_no_existe(cuenta):
    """Desde el alta no hay id: va el nombre capturado."""
    cuenta.llamar.return_value = {**RESPUESTA, "requerimiento": {"id": "nuevo", "confianza": 95}, "indicaciones": None}
    res = cuenta.probar_revision_ia(ARCHIVO, ["Indica la suma"], "", nombre="Fianza", ambito="Empresa")
    assert "- nuevo: Fianza (ámbito Empresa)" in cuenta.llamar.call_args.args[1]
    assert res["decision"] == "Aprobado"

    with pytest.raises(Exception) as exc:
        cuenta.probar_revision_ia(ARCHIVO, [], "")
    assert "nombre" in mensaje(exc)


@pytest.mark.unit
@pytest.mark.target("_req_solo_mi_cuenta")
def test_un_contratista_con_acceso_a_la_cuenta_no_ve_ni_cambia_el_prompt(cuenta):
    assert cuenta.get_requerimiento(REQ)["prompt_ia"] == PROMPT_IA
    assert cuenta.list_requerimientos()["items"][0]["prompt_ia"] == PROMPT_IA

    cuenta.activa.return_value = "contratista1"
    assert "prompt_ia" not in cuenta.get_requerimiento(REQ)
    assert "prompt_ia" not in cuenta.list_requerimientos()["items"][0]
    for fn, args in ((cuenta.save_revision_ia, (REQ, [], "x")), (cuenta.probar_revision_ia, (ARCHIVO, [], "x", REQ))):
        with pytest.raises(Exception) as exc:
            fn(*args)
        assert "empresa de la cuenta" in mensaje(exc)
    cuenta.save_requerimiento(entrada(prompt_ia=""), REQ)  # no lo puede borrar
    f = cuenta.ctr_f["requerimientos_de_cumplimiento"]
    assert cuenta.patch.call_args.args[2][f["prompt_ia"]] == PROMPT_IA


@pytest.mark.unit
@pytest.mark.target("analizar_documento")
@pytest.mark.parametrize("respuesta, exige, decision", [
    ({"exige": True, "cumple": None, "motivo": "el sello no se alcanza a ver"}, True, "Pendiente"),
    ({"exige": False, "cumple": None, "motivo": ""}, False, "Aprobado"),
    ({"exige": False, "cumple": False, "motivo": "no trae sello"}, True, "Pendiente"),  # se contradice: manda el incumplimiento
    ({"cumple": None}, True, "Pendiente"),
    (None, True, "Pendiente"),
])
def test_lo_que_la_ia_no_confirma_del_prompt_queda_por_revisar(cuenta, respuesta, exige, decision):
    """Paco (12-23). Si falla, se aprueba solo un documento sin haber visto lo
    que el cliente pidió; o al revés, un prompt que solo explica cómo leer el
    documento manda todo a revisión manual."""
    cuenta.llamar.return_value = {**RESPUESTA, "indicaciones": respuesta}
    res = cuenta.probar_revision_ia(ARCHIVO, ["Está pagada"], PROMPT_IA, REQ)
    assert res["analisis"]["indicaciones"]["exige"] is exige and res["decision"] == decision


@pytest.mark.unit
@pytest.mark.target("probar_revision_ia")
def test_una_prueba_lenta_dice_que_la_ia_tardo(cuenta, mocker):
    """Si falla, sanic corta a los 60 s y la pantalla enseña un error genérico."""
    import asyncio
    import time

    from lkf_addons.accesos import routes

    mocker.patch.object(routes, "PRUEBA_IA_SEGUNDOS", 0.05)
    mocker.patch.object(routes, "_ocr_payload", return_value={})
    mocker.patch.object(routes.service, "probar_revision_ia", lambda *a: time.sleep(0.3))
    with pytest.raises(Exception) as exc:
        asyncio.run(routes.post_probar_revision_ia(None))
    assert "tardó demasiado" in mensaje(exc) and "504" in str(exc.value)
