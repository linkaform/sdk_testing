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


def indicaciones_en(prompt):
    """Lo que va entre <indicaciones> y </indicaciones>; None si el prompt no trae la sección."""
    if "</indicaciones>" not in prompt:
        return None
    return prompt.rsplit("<indicaciones>", 1)[1].split("</indicaciones>")[0].strip()


def pide(prompt, llave):
    """El JSON de respuesta que se le pide a la IA trae esa llave."""
    return f'"{llave}":' in prompt


def entrada(**extra):
    return {"nombre": "Póliza", "tipo": "Documento", "ambito": "Empresa", "criterios": ["Está pagada"], **extra}


@pytest.mark.unit
@pytest.mark.target("analizar_documento")
def test_el_prompt_del_cliente_se_suma_al_relee_su_cuenta(cuenta):
    """Va tal cual, con llaves y comillas, sin quitar el formato que esperamos.
    Si falla, la IA ignora lo que pidió el cliente o su respuesta llega rota."""
    out = cuenta.analizar_documento(ARCHIVO, REQ, empresa_id="ctr1")
    prompt = cuenta.llamar.call_args.args[1]
    assert indicaciones_en(prompt) == PROMPT_IA
    assert pide(prompt, "indicaciones") and pide(prompt, "exige") and pide(prompt, "extraccion")
    assert cuenta._ctr_hoy().isoformat() in prompt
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
    assert cuenta._ctr_hoy().isoformat() not in prompt
    assert "indicaciones" not in prompt.lower() and "indicaciones" not in out
    assert pide(prompt, "criterios") and pide(prompt, "propietario")


@pytest.mark.unit
@pytest.mark.target("analizar_documento")
def test_con_criterios_y_sin_prompt_no_se_piden_indicaciones(cuenta):
    """Si falla, la IA contesta de unas indicaciones que nadie escribió."""
    cuenta.guardado["answers"].pop(cuenta.ctr_f["requerimientos_de_cumplimiento"]["prompt_ia"])
    out = cuenta.analizar_documento(ARCHIVO, REQ, empresa_id="ctr1")
    prompt = cuenta.llamar.call_args.args[1]
    assert cuenta._ctr_hoy().isoformat() in prompt
    assert indicaciones_en(prompt) is None and not pide(prompt, "indicaciones") and "indicaciones" not in out


def aprobacion_que_ve(acc, empresa, decision):
    """La aprobación de cli1 como la recibe `empresa`. La nota puede citar el prompt."""
    f = acc.ctr_f["documentos_de_cumplimiento"]
    rec = {"_id": "d1", "answers": {f["dueno_empresa_id"]: "ctr1", f["aprobaciones"]: [{
        f["aprobacion_cliente_id"]: "cli1", f["aprobacion_decision"]: opt(decision), f["aprobacion_motivo"]: "no trae sello"}]}}
    return acc.doc_out(rec, empresa)["aprobaciones"][0]


@pytest.mark.unit
@pytest.mark.target("doc_out")
def test_la_nota_de_un_pendiente_la_ve_su_cliente(cuenta):
    """Es para su revisor."""
    assert "motivo" in aprobacion_que_ve(cuenta, "cli1", "Pendiente")


@pytest.mark.unit
@pytest.mark.target("doc_out")
def test_la_nota_de_un_pendiente_no_la_ve_el_contratista(cuenta):
    """Le mostraría lo que el cliente busca."""
    assert "motivo" not in aprobacion_que_ve(cuenta, "ctr1", "Pendiente")


@pytest.mark.unit
@pytest.mark.target("doc_out")
def test_la_nota_de_un_pendiente_no_sale_si_no_se_sabe_quien_la_pide(cuenta):
    """Sin empresa no se manda."""
    assert "motivo" not in aprobacion_que_ve(cuenta, None, "Pendiente")


@pytest.mark.unit
@pytest.mark.target("doc_out")
def test_el_motivo_de_un_rechazo_si_lo_ve_el_contratista(cuenta):
    """Tiene que saber qué corregir."""
    assert "motivo" in aprobacion_que_ve(cuenta, "ctr1", "Rechazado")


def decidir(criterio, cumple, exige=True):
    """
    Paco (12-23): lo que solo está en el prompt queda por revisar. Si falla,
    un texto ambiguo rechaza documentos buenos. Regresa (decisión, motivo)
    según lo que contestó la IA del criterio y del prompt.
    """
    from lkf_addons.accesos.contratistas_documentos import doc_auto_decision

    lectura = {"legible": True, "confianza": 90, "mapeo": {"id": REQ, "confianza": 95},
               "propietario": {"id": "ctr1", "confianza": 95}, "campos": {}, "alertas": [],
               "criterios": [{"texto": "Está pagada", "cumple": criterio, "motivo": ""}],
               "indicaciones": {"exige": exige, "cumple": cumple, "motivo": "no trae sello"}}
    return doc_auto_decision(lectura, 85, "2026-06-15", None, REQ, "ctr1")


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_un_prompt_incumplido_deja_por_revisar():
    """El criterio sí se cumple: no se rechaza."""
    decision, motivo = decidir(criterio=True, cumple=False)
    assert decision == "Pendiente" and "Indicaciones del cliente: no trae sello." in motivo


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_un_prompt_sin_confirmar_deja_por_revisar():
    """La IA no pudo ver lo que pide el prompt."""
    decision, motivo = decidir(criterio=True, cumple=None)
    assert decision == "Pendiente"
    assert "No se pudieron confirmar las indicaciones del cliente: no trae sello." in motivo


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_un_prompt_que_no_exige_nada_no_detiene_la_aprobacion():
    """Solo explica cómo leer el documento."""
    assert decidir(criterio=True, cumple=None, exige=False)[0] == "Aprobado"


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_se_aprueba_si_se_cumplen_el_criterio_y_el_prompt():
    """Todo se cumple."""
    assert decidir(criterio=True, cumple=True)[0] == "Aprobado"


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_un_criterio_incumplido_rechaza_aunque_el_prompt_tampoco_se_cumpla():
    """El criterio manda sobre el prompt."""
    decision, motivo = decidir(criterio=False, cumple=False)
    assert decision == "Rechazado" and "No cumple: Está pagada" in motivo


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_un_criterio_incumplido_rechaza_aunque_el_prompt_quede_sin_confirmar():
    """El criterio manda sobre el prompt."""
    decision, motivo = decidir(criterio=False, cumple=None)
    assert decision == "Rechazado" and "No cumple: Está pagada" in motivo


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
def test_un_criterio_sin_confirmar_y_un_prompt_incumplido_dan_los_dos_motivos():
    """El revisor ve las dos cosas."""
    decision, motivo = decidir(criterio=None, cumple=False)
    assert decision == "Pendiente"
    assert "No se pudo confirmar: Está pagada. Indicaciones del cliente: no trae sello." in motivo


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


def prompt_tras_editar(acc, **extra):
    acc.save_requerimiento(entrada(**extra), REQ)
    return acc.patch.call_args.args[2].get(acc.ctr_f["requerimientos_de_cumplimiento"]["prompt_ia"])


@pytest.mark.unit
@pytest.mark.target("save_requerimiento")
def test_editar_el_requerimiento_conserva_el_prompt_si_no_viene(cuenta):
    """El front anterior no manda la llave."""
    assert prompt_tras_editar(cuenta) == PROMPT_IA


@pytest.mark.unit
@pytest.mark.target("save_requerimiento")
def test_editar_el_requerimiento_cambia_el_prompt(cuenta):
    """El que se manda reemplaza al guardado."""
    assert prompt_tras_editar(cuenta, prompt_ia="Otro") == "Otro"


@pytest.mark.unit
@pytest.mark.target("save_requerimiento")
def test_editar_el_requerimiento_con_el_prompt_vacio_lo_quita(cuenta):
    """Vacío no es lo mismo que no mandarlo."""
    assert prompt_tras_editar(cuenta, prompt_ia="") is None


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
    assert "Indica la suma" in prompt and "Está pagada" not in prompt
    assert indicaciones_en(prompt) == "Sin guardar"
    assert prompt.count(REQ) >= 2  # en la lista y como esperado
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
    renglones = cuenta.llamar.call_args.args[1].splitlines()
    assert any(all(x in r for x in ("nuevo", "Fianza", "Empresa")) for r in renglones), "No va en la lista con su ámbito"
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


def trae_vencimiento(acc, **respuesta):
    """Si se pierde un vencimiento, se calcularía otro por la emisión y se aprobaría uno falso."""
    acc.llamar.return_value = {**RESPUESTA, "campos": {"vigencia_inicio": "2026-06-10"}, **respuesta}
    return acc.analizar_documento(ARCHIVO, REQ, empresa_id="ctr1")["trae_vencimiento"]


@pytest.mark.unit
@pytest.mark.target("analizar_documento")
def test_un_vencimiento_en_otro_formato_cuenta_como_que_lo_trae(cuenta):
    """No se entiende como fecha, pero ahí está."""
    assert trae_vencimiento(cuenta, campos={"vigencia_inicio": "2026-06-10", "vigencia_fin": "01/07/2026"}) is True


@pytest.mark.unit
@pytest.mark.target("analizar_documento")
def test_un_vencimiento_en_los_datos_extraidos_cuenta_como_que_lo_trae(cuenta):
    """Un REPSE lo puede traer solo ahí."""
    assert trae_vencimiento(cuenta, extraccion={"fecha_vencimiento": "2026-07-01"}) is True


@pytest.mark.unit
@pytest.mark.target("analizar_documento")
def test_un_acuse_que_solo_trae_emision_no_trae_vencimiento(cuenta):
    """Es el que sí se calcula."""
    assert trae_vencimiento(cuenta) is False


def probar_con_respuesta(acc, indicaciones):
    """
    Paco (12-23). Si falla, se aprueba solo un documento sin haber visto lo
    que el cliente pidió; o al revés, un prompt que solo explica cómo leer el
    documento manda todo a revisión manual. Regresa (exige, decisión) con lo
    que contestó la IA del prompt.
    """
    acc.llamar.return_value = {**RESPUESTA, "indicaciones": indicaciones}
    res = acc.probar_revision_ia(ARCHIVO, ["Está pagada"], PROMPT_IA, REQ)
    return res["analisis"]["indicaciones"]["exige"], res["decision"]


@pytest.mark.unit
@pytest.mark.target("analizar_documento")
def test_queda_por_revisar_si_la_ia_no_alcanza_a_ver_lo_que_pide_el_prompt(cuenta):
    """cumple = null."""
    respuesta = {"exige": True, "cumple": None, "motivo": "el sello no se alcanza a ver"}
    assert probar_con_respuesta(cuenta, respuesta) == (True, "Pendiente")


@pytest.mark.unit
@pytest.mark.target("analizar_documento")
def test_se_aprueba_si_la_ia_dice_que_el_prompt_no_exige_nada(cuenta):
    """exige = false."""
    assert probar_con_respuesta(cuenta, {"exige": False, "cumple": None, "motivo": ""}) == (False, "Aprobado")


@pytest.mark.unit
@pytest.mark.target("analizar_documento")
def test_queda_por_revisar_si_la_ia_se_contradice_con_el_prompt(cuenta):
    """Dice que no exige nada pero que no se cumple: manda el incumplimiento."""
    respuesta = {"exige": False, "cumple": False, "motivo": "no trae sello"}
    assert probar_con_respuesta(cuenta, respuesta) == (True, "Pendiente")


@pytest.mark.unit
@pytest.mark.target("analizar_documento")
def test_queda_por_revisar_si_la_ia_no_dice_si_el_prompt_exige_algo(cuenta):
    """Falta la llave exige."""
    assert probar_con_respuesta(cuenta, {"cumple": None}) == (True, "Pendiente")


@pytest.mark.unit
@pytest.mark.target("analizar_documento")
def test_queda_por_revisar_si_la_ia_no_contesta_del_prompt(cuenta):
    """No mandó la sección."""
    assert probar_con_respuesta(cuenta, None) == (True, "Pendiente")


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
