# coding: utf-8

"""Contratistas: la IA aprueba sola los documentos de contratistas cuando su
lectura llega al umbral que configuró el cliente (2612-1867). Back:
contratistas_documentos.py (doc_auto_aprobable, get/set_umbral_ia,
aprobar_documento_ia) y contratistas_sync.py (_sync_in_documento lo encola).

Regla: la cuenta del cliente relee el archivo con su IA (la lectura que manda
el contratista no cuenta) y aprueba solo con umbral (70-95), documento
legible, confianza >= umbral, el mismo requerimiento, sin alertas de error y
sin vigencia vencida. Sin umbral nada cambia.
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
@pytest.mark.target("doc_auto_aprobable")
@pytest.mark.parametrize("cambio, umbral, aprueba", [
    ({}, 85, True),
    ({}, 88, True),
    ({}, 90, False),
    ({}, None, False),
    ({"legible": False}, 70, False),
    ({"alertas": [{"nivel": "error", "titulo": "El RFC no coincide"}]}, 70, False),
    ({"alertas": [{"nivel": "aviso", "titulo": "Ya hay un documento"}]}, 70, True),
    ({"campos": {"vigencia_fin": "2026-06-14"}}, 70, False),
    ({"confianza": "no es número"}, 70, False),
    ({"mapeo": {"id": "otro", "confianza": 90}}, 70, False),
    ({"mapeo": {"id": None, "confianza": 0}}, 70, False),
    ({"propietario": {"id": "otro_empleado", "confianza": 90}}, 70, False),
    ({"propietario": {"id": None, "confianza": 0}}, 70, False),
])
def test_la_ia_aprueba_solo_con_umbral_confianza_y_sin_errores(cambio, umbral, aprueba):
    """
    Pato (junta 12-16): los directores quieren que la IA apruebe sola. Solo
    aprueba si hay umbral configurado, el documento es legible, la confianza
    llega al umbral y no hay alertas de error ni vigencia vencida (un aviso
    no la frena). Además la IA tiene que reconocer el mismo requerimiento
    del documento y el mismo dueño (no el IMSS de otro trabajador).
    Si falla, entran documentos vencidos, con otro RFC o que no son el que
    se pide sin que nadie los revise, o la IA aprueba en cuentas que no lo
    pidieron.
    """
    from lkf_addons.accesos.contratistas_documentos import doc_auto_aprobable

    assert doc_auto_aprobable({**BUENA, **cambio}, umbral, HOY, requerimiento_id=REQ, propietario_id="emp1") is aprueba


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

    assert acc.aprobar_documento_ia("d1") is True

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
    ("Pendiente", {**BUENA, "confianza": 75}, 80),
    ("Pendiente", BUENA, None),          # la cuenta no prendió la aprobación automática
])
def test_la_ia_no_aprueba_si_ya_hay_decision_o_no_llega_al_umbral(cliente_con_umbral, mocker, decision, lectura, umbral):
    """
    Una revisión manual siempre manda sobre la IA, abajo del umbral el
    documento sigue Pendiente y sin umbral ni siquiera se lee (no gasta IA).
    Si falla, la IA pisa el rechazo de un revisor o aprueba de más.
    """
    acc = cliente_con_umbral
    acc.get_umbral_ia.return_value = {"umbral": umbral}
    _, rec = _doc_pendiente(acc, decision)
    mocker.patch.object(acc, "_ctr_get", return_value=rec)
    analizar = mocker.patch.object(acc, "analizar_documento", return_value=lectura)
    patch = mocker.patch.object(acc, "_ctr_patch")

    assert acc.aprobar_documento_ia("d1") is False
    patch.assert_not_called()
    if decision != "Pendiente" or umbral is None:
        analizar.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("aprobar_documento_ia_y_avisar")
@pytest.mark.parametrize("aprobo", [True, False])
def test_la_decision_de_la_ia_regresa_al_contratista(accesos_no_api, mocker, aprobo):
    """
    Cuando la IA aprueba, la decisión viaja de regreso a la cuenta del
    contratista igual que una aprobación manual; si no aprueba no se manda
    nada. Si falla, el contratista nunca ve su documento aprobado.
    """
    acc = accesos_no_api
    mocker.patch.object(acc, "aprobar_documento_ia", return_value=aprobo)
    sync = mocker.patch.object(acc, "sync_decision_documento")

    acc.aprobar_documento_ia_y_avisar("d1")

    assert sync.called is aprobo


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

    assert acc.aprobar_documento_ia("d1") is False
    patch.assert_not_called()
