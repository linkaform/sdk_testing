# coding: utf-8

"""Contratistas: la IA decide sola los documentos de contratistas cuando su
lectura llega al umbral que configuró el cliente (2612-1867; rechazo con
motivo y criterios del requerimiento: junta 12-18). Back:
contratistas_documentos.py (doc_auto_decision, get/set_umbral_ia,
aprobar_documento_ia, review_documento), contratistas_documentos_ia.py
(criterios en analizar_documento) y contratistas_sync.py
(_sync_in_documento lo encola).

Regla: la cuenta del cliente relee el archivo con su IA (la lectura que manda
el contratista no cuenta). Con umbral (70-95) aprueba, rechaza con motivo
cuando está segura (ilegible, otro requerimiento u otro dueño, vencido o un
criterio que no se cumple) o deja Pendiente con el motivo para el revisor.
Sin umbral nada cambia. Una persona puede cambiar después lo que decidió la IA.
"""

import pytest
import simplejson

from .test_unit_cases import hoy_fijo, mensaje

pytestmark = pytest.mark.back("sanic")

HOY = "2026-06-15"
REQ = "6900000000000000000000r1"
BUENA = {"legible": True, "confianza": 88, "alertas": [],
         "mapeo": {"id": REQ, "confianza": 90}, "propietario": {"id": "emp1", "confianza": 90},
         "campos": {"vigencia_fin": "2027-01-31"}}


def opt(valor):
    """lkf_addons de Sanic no existe en el contenedor de addons: se importa al usarlo."""
    from lkf_addons.accesos.contratistas_contratos import opt as _opt
    return _opt(valor)


@pytest.mark.unit
@pytest.mark.target("doc_auto_decision")
@pytest.mark.parametrize("cambio, umbral, decision, motivo", [
    ({}, 85, "Aprobado", ""),
    ({}, 88, "Aprobado", ""),
    ({}, 90, "Pendiente", "Confianza"),
    ({}, None, None, ""),
    ({"legible": False}, 70, "Rechazado", "No se pudo leer"),
    ({"confianza": "no es número"}, 70, "Pendiente", "Confianza"),
    ({"alertas": [{"nivel": "error", "titulo": "El RFC no coincide"}]}, 70, "Pendiente", "El RFC no coincide"),
    ({"alertas": [{"nivel": "aviso", "titulo": "Ya hay un documento"}]}, 70, "Aprobado", ""),
    ({"campos": {"vigencia_fin": "2026-06-14"}}, 70, "Rechazado", "venció el 2026-06-14"),
    ({"mapeo": {"id": "otro", "confianza": 90}}, 70, "Rechazado", "no corresponde al requerimiento"),
    ({"mapeo": {"id": "otro", "confianza": 60}}, 70, "Pendiente", "otro requerimiento"),
    # El esperado no iba en la lista del prompt (inactivo o más de 200): la IA no podía elegirlo.
    ({"mapeo": {"id": "otro", "confianza": 95}, "esperado_en_lista": False}, 70, "Pendiente", "otro requerimiento"),
    ({"mapeo": {"id": None, "confianza": 0}}, 70, "Pendiente", "No se reconoció qué requerimiento"),
    ({"propietario": {"id": "otro_empleado", "confianza": 90}}, 70, "Rechazado", "otra persona"),
    ({"propietario": {"id": "otro_empleado", "confianza": 60}}, 70, "Pendiente", "sin certeza"),
    ({"propietario": {"id": None, "confianza": 0}}, 70, "Pendiente", "No se reconoció a quién"),
    ({"criterios": [{"texto": "Trae la edad", "cumple": False, "motivo": "no viene la edad"}]}, 70,
     "Rechazado", "No cumple: Trae la edad (no viene la edad)."),
    ({"criterios": [{"texto": "Trae la edad", "cumple": None, "motivo": ""}]}, 70,
     "Pendiente", "No se pudo confirmar: Trae la edad"),
    ({"criterios": [{"texto": "Trae la edad", "cumple": True, "motivo": "dice 34 años"}]}, 70, "Aprobado", ""),
])
def test_la_ia_decide_con_umbral_y_explica_el_motivo(cambio, umbral, decision, motivo):
    """
    Pato (juntas 12-16 y 12-18): la IA aprueba sola y, si el documento no es
    el que se pide, rechaza y le dice al contratista por qué ("no viene la
    edad"), sin que nadie lo revise. Solo rechaza cuando está segura
    (confianza >= umbral): ilegible, otro requerimiento u otro dueño con
    certeza, vencido o un criterio del requerimiento que no se cumple. Lo
    dudoso (confianza baja, RFC distinto, criterio sin respuesta) queda
    Pendiente con su motivo para el revisor. Sin umbral no decide nada.
    Si falla, entran documentos que no son el que se pide, o la IA rechaza
    sin estar segura y el contratista no sabe qué corregir.
    """
    from lkf_addons.accesos.contratistas_documentos import doc_auto_decision

    d, m = doc_auto_decision({**BUENA, **cambio}, umbral, HOY, requerimiento_id=REQ, propietario_id="emp1")
    assert d == decision
    assert (m == "") if not motivo else (motivo in m)


@pytest.mark.unit
@pytest.mark.target("set_umbral_ia")
@pytest.mark.parametrize("valor, guardado", [(80, 80), ("75", 75), (None, None), ("", None)])
def test_el_umbral_se_guarda_en_la_empresa_propia_entre_70_y_95(accesos_no_api, mocker, valor, guardado):
    """
    El umbral es global de la cuenta y vive en la empresa propia (forma
    Empresas). Solo acepta 70 a 95; vacío lo apaga y quita el campo. Si
    falla, la cuenta aprueba con un umbral que nadie configuró o se pierde.
    Solo lo cambia un usuario de la empresa propia.
    """
    acc = accesos_no_api
    campo = acc.ctr_f["empresas"]["ia_umbral_aprobacion"]
    mocker.patch.object(acc, "EMPRESAS_FORM", 9100, create=True)
    mocker.patch.object(acc, "ctr_empresa_propia", return_value={"_id": "e1", "answers": {"x": 1, campo: 90}})
    activa = mocker.patch.object(acc, "ctr_empresa_activa_id", return_value="e1")
    patch = mocker.patch.object(acc, "_ctr_patch")

    assert acc.set_umbral_ia(valor) == {"umbral": guardado}
    answers = patch.call_args.args[2]
    assert answers.get(campo) == guardado and answers["x"] == 1

    for malo in (50, 99, "abc"):
        with pytest.raises(Exception) as exc:
            acc.set_umbral_ia(malo)
        assert "umbral" in mensaje(exc).lower()

    # Un contratista que trabaja dentro de la cuenta no puede prenderla.
    activa.return_value = "contratista1"
    with pytest.raises(Exception) as exc:
        acc.set_umbral_ia(80)
    assert "empresa de la cuenta" in mensaje(exc)


def _doc_pendiente(acc, decision="Pendiente"):
    f = acc.ctr_f["documentos_de_cumplimiento"]
    return f, {"_id": "d1", "answers": {
        f["requerimiento_id"]: REQ, f["dueno_empresa_id"]: "ctr1", f["dueno_empleado_id"]: "emp1",
        f["archivo"]: [{"file_name": "imss.pdf", "file_url": "https://x/imss.pdf"}],
        # La lectura del contratista dice 99: no debe contar.
        f["lectura_ia"]: simplejson.dumps({**BUENA, "confianza": 99}),
        f["aprobaciones"]: [{f["aprobacion_cliente_id"]: "cli1", f["aprobacion_cliente"]: "Cliente Uno",
                             f["aprobacion_decision"]: opt(decision)}],
        f["versiones"]: [{f["version_numero"]: 1, f["version_estatus"]: opt("Por revisar")}],
    }}


@pytest.fixture
def cliente_con_umbral(accesos_no_api, mocker):
    acc = accesos_no_api
    hoy_fijo(acc, mocker)
    mocker.patch.object(acc, "get_umbral_ia", return_value={"umbral": 80})
    mocker.patch.object(acc, "ctr_empresa_propia", return_value={"_id": "cli1", "answers": {}})
    mocker.patch.object(acc, "ai", object(), create=True)
    mocker.patch.object(acc, "_doc_estatus", return_value="Aceptado")
    mocker.patch.object(acc, "_doc_recalcular")
    return acc


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia")
def test_el_cliente_relee_el_documento_y_lo_aprueba_a_nombre_de_la_ia(cliente_con_umbral, mocker):
    """
    La cuenta del cliente vuelve a leer el archivo con su propia IA (la
    lectura que manda el contratista no cuenta: la podría editar). Si llega
    al umbral queda Aprobado con revisor "IA (88 %)", fecha y la versión
    vigente con el mismo estatus. Si falla, un contratista se aprueba solo
    mandando "confianza 99", o no se sabe quién aprobó.
    """
    acc = cliente_con_umbral
    f, rec = _doc_pendiente(acc)
    mocker.patch.object(acc, "_ctr_get", return_value=rec)
    analizar = mocker.patch.object(acc, "analizar_documento", return_value=BUENA)
    patch = mocker.patch.object(acc, "_ctr_patch")

    assert acc.aprobar_documento_ia("d1") == "Aprobado"

    assert analizar.call_args.args[:3] == ({"name": "imss.pdf", "file_url": "https://x/imss.pdf"}, REQ, "emp1")
    assert analizar.call_args.kwargs["empresa_id"] == "ctr1"
    a = patch.call_args.args[2]
    apr = a[f["aprobaciones"]][0]
    assert apr[f["aprobacion_decision"]] == opt("Aprobado")
    assert apr[f["aprobacion_revisor"]] == "IA (88 %)" and apr[f["aprobacion_fecha"]]
    assert a[f["versiones"]][-1][f["version_estatus"]] == opt("Aceptado")


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia")
@pytest.mark.parametrize("decision, lectura, umbral", [
    ("Rechazado", BUENA, 80),            # ya lo revisó una persona
    ("Pendiente", BUENA, None),          # la cuenta no prendió la aprobación automática
])
def test_la_ia_no_decide_si_ya_hay_decision_o_no_hay_umbral(cliente_con_umbral, mocker, decision, lectura, umbral):
    """
    Una revisión manual siempre manda sobre la IA y sin umbral ni siquiera
    se lee (no gasta IA). Si falla, la IA pisa el rechazo de un revisor o
    decide en cuentas que no lo pidieron.
    """
    acc = cliente_con_umbral
    acc.get_umbral_ia.return_value = {"umbral": umbral}
    _, rec = _doc_pendiente(acc, decision)
    mocker.patch.object(acc, "_ctr_get", return_value=rec)
    analizar = mocker.patch.object(acc, "analizar_documento", return_value=lectura)
    patch = mocker.patch.object(acc, "_ctr_patch")

    assert acc.aprobar_documento_ia("d1") is None
    patch.assert_not_called()
    if decision != "Pendiente" or umbral is None:
        analizar.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia_y_avisar")
@pytest.mark.parametrize("decidio, avisa", [("Aprobado", True), ("Rechazado", True), ("Pendiente", False), (None, False)])
def test_la_decision_de_la_ia_regresa_al_contratista(accesos_no_api, mocker, decidio, avisa):
    """
    Cuando la IA aprueba o rechaza, la decisión viaja de regreso a la cuenta
    del contratista igual que una manual (el rechazo con su motivo); si lo
    deja Pendiente no se manda nada. Si falla, el contratista nunca ve su
    documento aprobado ni sabe por qué se lo rechazaron.
    """
    acc = accesos_no_api
    mocker.patch.object(acc, "aprobar_documento_ia", return_value=decidio)
    sync = mocker.patch.object(acc, "sync_decision_documento")

    acc.aprobar_documento_ia_y_avisar("d1")

    assert sync.called is avisa


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia")
@pytest.mark.parametrize("cambio", ["rechazo_manual", "version_nueva"])
def test_la_ia_no_pisa_lo_que_cambio_mientras_leia(cliente_con_umbral, mocker, cambio):
    """
    La lectura con IA tarda de 10 a 60 s. Si mientras tanto un revisor
    rechazó el documento o el contratista subió otra versión, la IA no
    guarda nada: relee el registro antes de guardar. Si falla, la IA borra
    un rechazo manual o aprueba una versión que nunca leyó.
    """
    acc = cliente_con_umbral
    f, antes = _doc_pendiente(acc)
    _, despues = _doc_pendiente(acc, "Rechazado" if cambio == "rechazo_manual" else "Pendiente")
    if cambio == "version_nueva":
        despues["answers"][f["versiones"]] = despues["answers"][f["versiones"]] + [{f["version_numero"]: 2}]
    mocker.patch.object(acc, "_ctr_get", side_effect=[antes, despues])
    mocker.patch.object(acc, "analizar_documento", return_value=BUENA)
    patch = mocker.patch.object(acc, "_ctr_patch")

    assert acc.aprobar_documento_ia("d1") is None
    patch.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia")
def test_la_ia_rechaza_con_motivo_en_la_aprobacion_y_en_la_version(cliente_con_umbral, mocker):
    """
    Si un criterio no se cumple, la IA rechaza igual que un revisor: decisión
    Rechazado a nombre de "IA (88 %)", el motivo en su aprobación y en la
    versión (es lo que ve el contratista) y se recalcula el cumplimiento.
    Si falla, el contratista ve "Rechazado" sin saber qué corregir.
    """
    acc = cliente_con_umbral
    acc._doc_estatus.return_value = "Rechazado"
    f, rec = _doc_pendiente(acc)
    mocker.patch.object(acc, "_ctr_get", return_value=rec)
    lectura = {**BUENA, "criterios": [{"texto": "Trae la edad", "cumple": False, "motivo": "no viene la edad"}]}
    mocker.patch.object(acc, "analizar_documento", return_value=lectura)
    patch = mocker.patch.object(acc, "_ctr_patch")

    assert acc.aprobar_documento_ia("d1") == "Rechazado"

    a = patch.call_args.args[2]
    apr = a[f["aprobaciones"]][0]
    motivo = "No cumple: Trae la edad (no viene la edad)."
    assert apr[f["aprobacion_decision"]] == opt("Rechazado") and apr[f["aprobacion_revisor"]] == "IA (88 %)"
    assert apr[f["aprobacion_motivo"]] == motivo
    assert a[f["versiones"]][-1][f["version_motivo_rechazo"]] == motivo
    assert a[f["versiones"]][-1][f["version_estatus"]] == opt("Rechazado")
    acc._doc_recalcular.assert_called_once_with("ctr1", {"cli1"})


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia")
def test_la_ia_deja_pendiente_con_motivo_para_el_revisor(cliente_con_umbral, mocker):
    """
    Abajo del umbral la IA no decide, pero deja guardado por qué (revisor
    "IA (75 %)" y el motivo) para que el revisor lo vea; el documento sigue
    Pendiente, la versión sin motivo de rechazo y no se recalcula nada.
    Si falla, se pierde lo que leyó la IA y el revisor empieza de cero.
    """
    acc = cliente_con_umbral
    acc._doc_estatus.return_value = "Por revisar"
    f, rec = _doc_pendiente(acc)
    mocker.patch.object(acc, "_ctr_get", return_value=rec)
    mocker.patch.object(acc, "analizar_documento", return_value={**BUENA, "confianza": 75})
    patch = mocker.patch.object(acc, "_ctr_patch")

    assert acc.aprobar_documento_ia("d1") == "Pendiente"

    a = patch.call_args.args[2]
    apr = a[f["aprobaciones"]][0]
    assert apr[f["aprobacion_decision"]] == opt("Pendiente") and apr[f["aprobacion_revisor"]] == "IA (75 %)"
    assert "Confianza" in apr[f["aprobacion_motivo"]]
    assert f["version_motivo_rechazo"] not in a[f["versiones"]][-1]
    acc._doc_recalcular.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("analizar_documento")
def test_la_ia_revisa_los_criterios_del_requerimiento_esperado(accesos_no_api, mocker):
    """
    Cada requerimiento trae sus criterios de revisión (de fábrica según el
    tipo, y cada cliente pone los suyos). La IA los recibe en el prompt solo
    para el requerimiento esperado y regresa si cumple cada uno, en el mismo
    orden; un criterio que no se cumple sale como aviso para el contratista.
    Si falla, la IA aprueba un documento "muy chido" pero sin la edad.
    """
    acc = accesos_no_api
    hoy_fijo(acc, mocker)
    mocker.patch.object(acc, "ai", object(), create=True)
    mocker.patch.object(acc, "ctr_empresa_activa_id", return_value="ctr1")
    mocker.patch.object(acc, "ctr_empresa_propia", return_value={"_id": "ctr1"})
    mocker.patch.object(acc, "_dia_empresa", return_value={"id": "ctr1", "razon_social": "Ctr", "rfc": "", "nrps": []})
    mocker.patch.object(acc, "_dia_empleados", return_value=[])
    mocker.patch.object(acc, "_dia_duplicado", return_value=None)
    mocker.patch.object(acc, "_dia_requerimientos", return_value=[
        {"id": REQ, "nombre": "Licencia", "ambito": "Persona", "criterios": ["Está vigente", "Trae la edad"]},
        {"id": "r2", "nombre": "CSF", "ambito": "Empresa", "criterios": ["Criterio de otro requerimiento"]},
    ])
    llamar = mocker.patch.object(acc, "_dia_llamar", return_value={
        "legible": True, "confianza": 90, "requerimiento": {"id": REQ, "confianza": 90},
        "criterios": [{"cumple": True, "motivo": "vence en 2027"}, {"cumple": False, "motivo": "no viene la edad"}]})

    out = acc.analizar_documento({"file_url": "https://x/lic.jpg"}, REQ)

    prompt = llamar.call_args.args[1]
    assert "1. Está vigente" in prompt and "2. Trae la edad" in prompt
    assert "Criterio de otro requerimiento" not in prompt
    assert out["criterios"] == [{"texto": "Está vigente", "cumple": True, "motivo": "vence en 2027"},
                                {"texto": "Trae la edad", "cumple": False, "motivo": "no viene la edad"}]
    assert any(x["titulo"] == "No cumple: Trae la edad" and x["nivel"] == "aviso" for x in out["alertas"])


@pytest.mark.unit
@pytest.mark.target("review_documento")
def test_una_persona_puede_cambiar_lo_que_decidio_la_ia(accesos_no_api, mocker):
    """
    Lo que decidió la IA no es final: un revisor del cliente puede volver a
    revisarlo y su decisión reemplaza la de la IA (revisor, motivo y la
    versión sin el motivo de rechazo anterior). Si falla, un rechazo
    equivocado de la IA se queda para siempre.
    """
    acc = accesos_no_api
    f = acc.ctr_f["documentos_de_cumplimiento"]
    rec = {"_id": "d1", "answers": {
        f["dueno_empresa_id"]: "ctr1",
        f["compartido_con"]: [{f["compartido_con_id"]: "cli1", f["compartido_con_nombre"]: "Cliente Uno"}],
        f["aprobaciones"]: [{f["aprobacion_cliente_id"]: "cli1", f["aprobacion_cliente"]: "Cliente Uno",
                             f["aprobacion_decision"]: opt("Rechazado"), f["aprobacion_revisor"]: "IA (88 %)",
                             f["aprobacion_motivo"]: "No cumple: Trae la edad."}],
        f["versiones"]: [{f["version_numero"]: 1, f["version_motivo_rechazo"]: "No cumple: Trae la edad."}],
    }}
    mocker.patch.object(acc, "_doc_requiere_forma")
    mocker.patch.object(acc, "ctr_empresa_activa_id", return_value="cli1")
    mocker.patch.object(acc, "_doc_visible", return_value=rec)
    mocker.patch.object(acc, "_ctr_autor", return_value="Revisor Humano")
    mocker.patch.object(acc, "_doc_estatus", return_value="Aceptado")
    mocker.patch.object(acc, "_doc_recalcular")
    mocker.patch.object(acc, "get_documento", return_value={})
    patch = mocker.patch.object(acc, "_ctr_patch")

    acc.review_documento("d1", "Aprobado")

    a = patch.call_args.args[2]
    apr, = a[f["aprobaciones"]]
    assert apr[f["aprobacion_decision"]] == opt("Aprobado") and apr[f["aprobacion_revisor"]] == "Revisor Humano"
    assert f["aprobacion_motivo"] not in apr
    assert f["version_motivo_rechazo"] not in a[f["versiones"]][-1]


@pytest.mark.unit
@pytest.mark.target("analizar_documento")
@pytest.mark.parametrize("respuesta", [{}, [], "texto", {"confianza": 90}])
def test_una_respuesta_rota_de_la_ia_no_se_toma_como_documento_ilegible(accesos_no_api, mocker, respuesta):
    """
    Si el modelo regresa algo que no es su JSON (sin "legible"), es falla de
    la IA, no del documento: se avisa como error y no se rechaza al
    contratista con "No se pudo leer". Si falla, la IA rechaza documentos
    buenos cada vez que el modelo responde mal.
    """
    acc = accesos_no_api
    hoy_fijo(acc, mocker)
    mocker.patch.object(acc, "ai", object(), create=True)
    mocker.patch.object(acc, "ctr_empresa_activa_id", return_value="ctr1")
    mocker.patch.object(acc, "ctr_empresa_propia", return_value={"_id": "ctr1"})
    mocker.patch.object(acc, "_dia_empresa", return_value={"id": "ctr1", "razon_social": "Ctr", "rfc": "", "nrps": []})
    mocker.patch.object(acc, "_dia_empleados", return_value=[])
    mocker.patch.object(acc, "_dia_requerimientos", return_value=[])
    mocker.patch.object(acc, "_dia_llamar", return_value=respuesta)

    with pytest.raises(Exception) as exc:
        acc.analizar_documento({"file_url": "https://x/lic.jpg"}, REQ)
    assert "lectura válida" in mensaje(exc)


@pytest.mark.unit
@pytest.mark.target("_dia_requerimientos")
def test_los_criterios_se_leen_del_requerimiento_guardado(accesos_no_api, mocker):
    """
    Los criterios que la IA revisa salen del grupo de criterios de la forma
    de requerimientos (sin renglones vacíos). Si falla, la IA nunca recibe
    los criterios que capturó el cliente.
    """
    acc = accesos_no_api
    f = acc.ctr_f["requerimientos_de_cumplimiento"]
    mocker.patch.object(acc, "REQUERIMIENTOS_FORM", 9200, create=True)
    mocker.patch.object(acc, "_ctr_find", return_value=[{"_id": REQ, "answers": {
        f["nombre"]: "Licencia", f["ambito"]: opt("Persona"),
        f["criterios"]: [{f["criterio"]: "Trae la edad"}, {f["criterio"]: "  "}, {}]}}])

    assert acc._dia_requerimientos() == [{"id": REQ, "nombre": "Licencia", "ambito": "Persona",
                                          "criterios": ["Trae la edad"], "prompt_ia": ""}]


@pytest.mark.unit
@pytest.mark.target("doc_out")
def test_el_cliente_ve_su_aprobacion_con_revisor_y_motivo(accesos_no_api, mocker):
    """
    El front sabe que decidió la IA por mi_aprobacion (revisor "IA (N %)" y
    motivo) para dejar revisarlo otra vez y mostrar por qué. Si falla, un
    rechazo de la IA no se puede corregir desde la pantalla.
    """
    acc = accesos_no_api
    f = acc.ctr_f["documentos_de_cumplimiento"]
    mocker.patch.object(acc, "_doc_estatus", return_value="Rechazado")
    rec = {"_id": "d1", "answers": {f["aprobaciones"]: [
        {f["aprobacion_cliente_id"]: "cli1", f["aprobacion_cliente"]: "Cliente Uno", f["aprobacion_decision"]: opt("Rechazado"),
         f["aprobacion_revisor"]: "IA (88 %)", f["aprobacion_motivo"]: "No cumple: Trae la edad."},
        {f["aprobacion_cliente_id"]: "cli2", f["aprobacion_cliente"]: "Cliente Dos", f["aprobacion_decision"]: opt("Pendiente")}]}}

    out = acc.doc_out(rec, "cli1")

    assert out["mi_decision"] == "Rechazado"
    assert out["mi_aprobacion"] == {"decision": "Rechazado", "revisor": "IA (88 %)", "motivo": "No cumple: Trae la edad."}
    assert "mi_aprobacion" not in acc.doc_out(rec)


@pytest.mark.unit
@pytest.mark.target("sync_decision_documento")
@pytest.mark.parametrize("decision, manda_nota", [("Pendiente", False), ("Rechazado", True)])
def test_la_nota_de_la_ia_en_pendiente_no_viaja_al_contratista(accesos_no_api, mocker, decision, manda_nota):
    """
    Cuando la IA deja un documento Pendiente, su nota ("confianza menor al
    umbral") es para el revisor del cliente: si la decisión viaja (por ejemplo
    al comentar) va sin revisor ni motivo. Un rechazo sí lleva los dos. Si
    falla, el contratista ve "IA (75 %)" como si ya hubieran decidido.
    """
    acc = accesos_no_api
    f = acc.ctr_f["documentos_de_cumplimiento"]
    apr = {f["aprobacion_cliente_id"]: "cli1", f["aprobacion_decision"]: opt(decision),
           f["aprobacion_revisor"]: "IA (75 %)", f["aprobacion_motivo"]: "Nota", f["aprobacion_fecha"]: "2026-06-15"}
    mocker.patch.object(acc, "_ctr_get", return_value={"_id": "d1", "answers": {
        f["dueno_empresa_id"]: "ctr1", f["aprobaciones"]: [apr]}})
    mocker.patch.object(acc, "ctr_empresa_propia", return_value={"_id": "cli1"})
    mocker.patch.object(acc, "_ctr_find", return_value={"_id": "rel1"})
    mocker.patch.object(acc, "sync_conexion", return_value={"x": 1})
    llamar = mocker.patch.object(acc, "sync_llamar")

    acc.sync_decision_documento("d1")

    va = llamar.call_args.args[2]["aprobacion"]
    assert va[f["aprobacion_decision"]] == opt(decision)
    assert (f["aprobacion_revisor"] in va and f["aprobacion_motivo"] in va) is manda_nota
