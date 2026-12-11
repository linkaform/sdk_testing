# coding: utf-8

"""Tareas: lo que guarda cada acción (estatus, fechas, tiempos y evento), el tiempo pausado, las
validaciones del responsable, los comentarios, el parche a LinkaForm y la comparación de la
versión (updated_at). Specs operaciones-002. Complementa test_unit_cases.py.
"""

import pytest

from ..data.tareas_data import (
    EMPLEADO_NUEVO,
    FORM_TAREAS,
    FOTOS_CIERRE,
    HOY,
    ID_TAREA,
    JUSTIFICACION,
    MOTIVO_DESCARTE,
    MOTIVO_ESPERA,
    RESPONSABLE_ID,
    RESPONSABLE_NOMBRE,
    VERSION,
)
from .helpers import escritura, guardado, leer, quien, rechaza, reloj, renglones, tarea


pytestmark = pytest.mark.back("sanic")


@pytest.mark.unit
@pytest.mark.target("pause_tarea")
def test_pausar_guarda_el_estatus_la_hora_el_motivo_la_revision_y_deja_su_evento_y_su_comentario(tareas, mocker):
    """
    Spec 002, "Pausar": la tarea pasa a En espera, Pausada desde es la hora de ahora, y quedan
    el Motivo y la Próxima revisión (hoy ya vale). Deja el evento `pausada` con el motivo y la
    fecha, y el comentario opcional como comentario de usuario justo después.

    Por qué importa: de estos datos sale el Historial, "En espera desde" y el aviso de revisión;
    si se guardan a medias, la tarea queda En espera sin que nadie sepa por qué ni hasta cuándo.
    """
    f = tareas.fields
    reloj(tareas, mocker)
    parche = escritura(tareas, mocker)
    leer(tareas, mocker, tarea(tareas, "asignada"), quien())

    res = tareas.pause_tarea(
        id=ID_TAREA, wait_reason=MOTIVO_ESPERA, next_review=HOY, comment="Esperando la refacción",
        updated_at=VERSION,
    )

    answers, remove = guardado(parche)
    assert answers[f["status"]] == "en_espera"
    assert answers[f["paused_since"]] == "2026-12-11 12:00:00"
    assert answers[f["wait_reason"]] == MOTIVO_ESPERA
    assert answers[f["next_review"]] == HOY
    assert remove == []
    evento, comentario = renglones(tareas, answers)
    assert evento == {
        "evento": "pausada",
        "tipo": "sistema",
        "texto": "En espera: Compras. Próxima revisión: 2026-12-11",
        "detalle": {"motivo": MOTIVO_ESPERA, "proxima_revision": HOY},
    }
    assert (comentario["evento"], comentario["tipo"], comentario["texto"]) == (
        "comentario", "usuario", "Esperando la refacción",
    )
    assert res["status"] == "en_espera"


@pytest.mark.unit
@pytest.mark.target("resume_tarea", "_seconds_since")
def test_el_tiempo_pausado_se_acumula_en_cada_pausa(tareas, mocker):
    """
    Cada vez que se reanuda, la pausa que acaba de terminar se suma a lo que ya llevaba la tarea:
    una pausa de 2 h (10:00 a 12:00) y otra de 30 min que empezó a las 11:30 de otra vuelta dan
    7200 y luego 9000 s, no 1800.

    Por qué importa: una tarea pausada varias veces (esperando compras, luego un permiso) debe
    acumular todo su tiempo en espera; si cada pausa pisara a la anterior, solo contaría la última.
    """
    f = tareas.fields
    reloj(tareas, mocker)
    parche = escritura(tareas, mocker)

    leer(tareas, mocker, tarea(tareas, "en_espera", paused_since="2026-12-11 10:00:00", paused_seconds=0), quien())
    tareas.resume_tarea(id=ID_TAREA, updated_at=VERSION)
    answers, _ = guardado(parche)
    assert answers[f["paused_seconds"]] == 7200

    parche.reset_mock()
    leer(tareas, mocker, tarea(tareas, "en_espera", paused_since="2026-12-11 11:30:00", paused_seconds=7200), quien())
    tareas.resume_tarea(id=ID_TAREA, updated_at=VERSION)
    answers, _ = guardado(parche)
    assert answers[f["paused_seconds"]] == 9000
    assert renglones(tareas, answers)[0]["detalle"] == {"segundos_pausada": 1800}


@pytest.mark.unit
@pytest.mark.target("resume_tarea", "_seconds_since")
@pytest.mark.parametrize(
    "pausada_desde",
    [None, "2026-12-11 13:00:00", "ayer por la tarde"],
    ids=["sin-fecha", "fecha-futura", "fecha-ilegible"],
)
def test_reanudar_sin_pausada_desde_valida_suma_cero_y_no_truena(tareas, mocker, pausada_desde):
    """
    Una tarea En espera cuyo Pausada desde falta (migrada de la 001), está en el futuro (reloj
    desfasado) o no se entiende suma 0 s en lugar de truenar o restar tiempo; reanudar sigue
    funcionando y deja el evento con 0 segundos.

    Por qué importa: una tarea con un dato viejo no debe quedarse atorada En espera porque
    reanudarla da error.
    """
    f = tareas.fields
    reloj(tareas, mocker)
    parche = escritura(tareas, mocker)
    campos = {"paused_seconds": 300}
    if pausada_desde:
        campos["paused_since"] = pausada_desde
    leer(tareas, mocker, tarea(tareas, "en_espera", **campos), quien())

    tareas.resume_tarea(id=ID_TAREA, updated_at=VERSION)

    answers, _ = guardado(parche)
    assert answers[f["status"]] == "en_progreso"
    assert answers[f["paused_seconds"]] == 300
    assert renglones(tareas, answers)[0]["detalle"] == {"segundos_pausada": 0}


@pytest.mark.unit
@pytest.mark.target("_humanize")
@pytest.mark.parametrize(
    "segundos,texto",
    [
        (0, "0 s"),
        (45, "45 s"),
        (60, "1 min"),
        (3600, "1 h"),
        (5400, "1 h 30 min"),
        (86400, "1 d"),
        (90061, "1 d 1 h"),
        (3 * 86400 + 5 * 3600 + 7 * 60, "3 d 5 h"),
    ],
)
def test_la_duracion_del_evento_se_escribe_con_como_mucho_dos_unidades(tareas, segundos, texto):
    """
    El texto del evento `reanudada` ("Reanudada tras 1 h 30 min en espera") usa días, horas y
    minutos, con como mucho las dos unidades más grandes, y segundos solo si dura menos de un minuto.

    Por qué importa: es lo que lee quien revisa el Historial; "3 d 5 h 7 min" no cabe en el renglón.
    """
    assert tareas._humanize(segundos) == texto


@pytest.mark.unit
@pytest.mark.target("discard_tarea")
def test_descartar_guarda_motivo_justificacion_y_fecha_de_cierre_y_no_suma_la_ultima_pausa(tareas, mocker):
    """
    Spec 002, "Descartar": la tarea pasa a Descartada con Fecha cierre = ahora, el Motivo y la
    Justificación, y deja el evento `descartada` con el motivo. Si estaba En espera, la última
    pausa NO se suma a Tiempo pausado (la métrica usa Fecha cierre menos Pausada desde).

    Por qué importa: es la decisión que se tomó para el tiempo de las descartadas desde En espera;
    si se suma, la fase de métricas cuenta dos veces ese tramo.
    """
    f = tareas.fields
    reloj(tareas, mocker)
    parche = escritura(tareas, mocker)
    leer(tareas, mocker, tarea(
        tareas, "en_espera", paused_since="2026-12-11 10:00:00", paused_seconds=600,
    ), quien(supervisor=True))

    tareas.discard_tarea(
        id=ID_TAREA, discard_reason=MOTIVO_DESCARTE, justification=f"  {JUSTIFICACION}  ", updated_at=VERSION,
    )

    answers, remove = guardado(parche)
    assert answers[f["status"]] == "descartada"
    assert answers[f["closed_at"]] == "2026-12-11 12:00:00"
    assert answers[f["discard_reason"]] == MOTIVO_DESCARTE
    assert answers[f["discard_justification"]] == JUSTIFICACION
    assert f["paused_seconds"] not in answers and remove == []
    assert renglones(tareas, answers) == [{
        "evento": "descartada",
        "tipo": "sistema",
        "texto": f"Descartada (Duplicada): {JUSTIFICACION}",
        "detalle": {"motivo": MOTIVO_DESCARTE},
    }]


@pytest.mark.unit
@pytest.mark.target("complete_tarea")
def test_completar_deja_el_comentario_de_cierre_como_comentario_de_usuario_despues_del_evento(tareas, mocker):
    """
    Spec 002, "Completar": el comentario de cierre es opcional y, si viene, se guarda como un
    renglón de usuario aparte (Evento = comentario) justo después del evento `completada`, que no
    lo lleva. Con fotos, el evento dice cuántas y el texto lo anota.

    Por qué importa: el Historial lee solo los renglones del sistema y Comentarios solo los de
    usuario; si el comentario se mezclara en el evento, saldría en el lugar equivocado.
    """
    reloj(tareas, mocker)
    parche = escritura(tareas, mocker)
    leer(tareas, mocker, tarea(tareas, "en_progreso"), quien())

    tareas.complete_tarea(
        id=ID_TAREA, comment="Se cambió la pieza", closing_photos=FOTOS_CIERRE, updated_at=VERSION,
    )

    evento, comentario = renglones(tareas, guardado(parche)[0])
    assert (evento["evento"], evento["tipo"]) == ("completada", "sistema")
    assert evento["texto"] == "Tarea completada con 2 fotos de cierre"
    assert evento["detalle"] == {"fotos": 2}
    assert (comentario["evento"], comentario["tipo"], comentario["texto"]) == (
        "comentario", "usuario", "Se cambió la pieza",
    )


@pytest.mark.unit
@pytest.mark.target("reassign_tarea", "_valid_responsible", "_require_key")
@pytest.mark.parametrize(
    "responsable,empleados,con_key,texto",
    [
        (RESPONSABLE_ID, [{"user_id": RESPONSABLE_ID, "name": RESPONSABLE_NOMBRE}], {RESPONSABLE_ID},
         "ya está a cargo de Pedro Parmo"),
        (EMPLEADO_NUEVO["user_id"], [EMPLEADO_NUEVO], {RESPONSABLE_ID}, "no tiene acceso a Tareas"),
        (EMPLEADO_NUEVO["user_id"], [], {EMPLEADO_NUEVO["user_id"]}, "no está en el catálogo de empleados"),
        (None, [EMPLEADO_NUEVO], {EMPLEADO_NUEVO["user_id"]}, "El responsable es obligatorio."),
    ],
    ids=["misma-persona", "sin-la-key-de-tareas", "fuera-del-catalogo", "sin-responsable"],
)
def test_reasignar_a_la_misma_persona_a_alguien_sin_la_key_o_sin_elegir_a_nadie_se_rechaza(
    tareas, mocker, responsable, empleados, con_key, texto
):
    """
    Spec 002, "Responsable": solo puede serlo un empleado del catálogo con Id de Usuario y con la
    key de Tareas (si no, no vería la tarea que se le asigna). Reasignar a quien ya la tiene, a
    alguien sin la key, a alguien fuera del catálogo o sin elegir a nadie da 400 y no escribe.

    Por qué importa: asignar a alguien que no entra a Tareas deja una tarea que nadie atiende y
    que su responsable ni sabe que existe.
    """
    parche = escritura(tareas, mocker)
    mocker.patch.object(tareas, "_employees", return_value=empleados)
    mocker.patch.object(tareas, "_users_with_key", return_value=con_key)
    leer(tareas, mocker, tarea(tareas, "asignada"), quien())

    with rechaza(400, texto):
        tareas.reassign_tarea(id=ID_TAREA, responsible=responsable, updated_at=VERSION)

    parche.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("add_comment")
def test_comentar_acepta_texto_o_archivos_incluso_en_una_tarea_cerrada_y_rechaza_uno_vacio(tareas, mocker):
    """
    Spec 002: un comentario lleva texto y/o multimedia (fotos; video, audio y documentos van en
    archivos), se guarda como renglón de usuario (Evento = comentario) y se agrega a los que ya
    había. Una tarea Completada o Descartada ya no se edita, pero sí se puede comentar ("si hay
    que corregir algo, se comenta"). Un comentario vacío del todo da 400.

    Por qué importa: es la única forma de dejar constancia en una tarea cerrada.
    """
    f = tareas.fields
    parche = escritura(tareas, mocker)
    previo = {f["comment_text"]: "Tarea creada", f["comment_type"]: "sistema", f["comment_event"]: "creada"}
    leer(tareas, mocker, tarea(tareas, "completada", comments=[previo]), quien())

    tareas.add_comment(id=ID_TAREA, text="  Quedó bien  ", photos=FOTOS_CIERRE[:1], updated_at=VERSION)

    answers, _ = guardado(parche)
    assert len(answers[f["comments"]]) == 2 and answers[f["comments"]][0] == previo
    nuevo = answers[f["comments"]][1]
    assert nuevo[f["comment_text"]] == "Quedó bien"
    assert nuevo[f["comment_type"]] == "usuario" and nuevo[f["comment_event"]] == "comentario"
    assert nuevo[f["comment_photos"]] == [{"file_name": "cierre-1.png", "file_url": FOTOS_CIERRE[0]["url"]}]

    parche.reset_mock()
    with rechaza(400, "El comentario necesita texto o un archivo."):
        tareas.add_comment(id=ID_TAREA, text="   ", updated_at=VERSION)
    parche.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("_patch")
def test_el_parche_manda_el_registro_completo_con_los_cambios_encima_y_quita_lo_que_se_pide(tareas):
    """
    patch_record de LinkaForm reemplaza `answers` completo (no mergea), así que _patch manda el
    registro leído con los cambios encima y sin los campos que se quitan; no modifica el registro
    que recibió, escribe con el JWT de la cuenta (el responsable no necesariamente puede editar
    lo que creó otro) y, si LinkaForm rechaza o falla, responde 400 con lo que dijo o 500.

    Por qué importa: es el único punto por el que Tareas escribe; si mandara solo los cambios, un
    guardado borraría el resto de la tarea.
    """
    f = tareas.fields
    registro = tarea(tareas, "en_espera", paused_since="2026-12-11 10:00:00", wait_reason=MOTIVO_ESPERA)
    tareas.lkf_api.get_metadata.return_value = {"form_id": FORM_TAREAS}
    tareas.lkf_api.patch_record.return_value = {"status_code": 200}

    tareas._patch(registro, {f["status"]: "en_progreso"}, remove=[f["paused_since"]])

    enviado = tareas.lkf_api.patch_record.call_args.kwargs
    assert enviado["record_id"] == ID_TAREA and enviado["jwt_settings_key"] == tareas.JWT_CUENTA
    assert enviado["data"]["form_id"] == FORM_TAREAS
    assert enviado["data"]["answers"] == {
        **{k: v for k, v in registro["answers"].items() if k != f["paused_since"]},
        f["status"]: "en_progreso",
    }
    assert registro["answers"][f["status"]] == "en_espera" and f["paused_since"] in registro["answers"]

    tareas.lkf_api.patch_record.return_value = {
        "status_code": 400, "json": {"6b1": {"label": "Estatus", "msg": ["Respuesta incorrecta"]}},
    }
    with rechaza(400, "No se pudo guardar la tarea: Estatus: Respuesta incorrecta"):
        tareas._patch(registro, {})
    tareas.lkf_api.patch_record.return_value = {"status_code": 500}
    with rechaza(500, "No se pudo guardar la tarea"):
        tareas._patch(registro, {})


@pytest.mark.unit
@pytest.mark.target("_check_version")
@pytest.mark.parametrize(
    "enviada",
    [
        "2026-12-11T17:30:15.123000Z",
        "2026-12-11T17:30:15.123Z",
        "2026-12-11T17:30:15.123456+00:00",
        "2026-12-11T11:30:15.123000-06:00",
    ],
    ids=["con-z", "milisegundos", "microsegundos-de-mas", "con-zona-horaria"],
)
def test_la_version_se_compara_en_milisegundos_sin_importar_como_se_escriba(tareas, enviada):
    """
    Mongo guarda la fecha con milisegundos (UTC) y get_tarea la regresa en ISO; el cliente la
    devuelve tal cual. Se compara el instante en milisegundos, así que una versión escrita con
    Z, con microsegundos de más o con otra zona horaria pero del mismo instante sí coincide.

    Por qué importa: un formato distinto no debe dar 409 a quien no tiene ninguna versión vieja.
    """
    tareas._check_version(tarea(tareas), enviada)


@pytest.mark.unit
@pytest.mark.target("_check_version")
@pytest.mark.parametrize(
    "enviada,status_code,texto",
    [
        (None, 400, "Falta updated_at"),
        ("", 400, "Falta updated_at"),
        ("ayer por la tarde", 400, "updated_at no es válido"),
        ("2026-12-11T17:30:15.124000Z", 409, "La tarea cambió, vuelve a cargarla."),
        ("2026-12-11T17:29:59.123000Z", 409, "La tarea cambió, vuelve a cargarla."),
    ],
    ids=["sin-version", "version-vacia", "version-ilegible", "un-milisegundo-despues", "un-segundo-antes"],
)
def test_una_version_ausente_ilegible_o_distinta_se_rechaza(tareas, enviada, status_code, texto):
    """
    Sin `updated_at` o con uno que no se entiende: 400 (el cliente está mal escrito). Con uno que
    entiende pero que no es el de la tarea, aunque sea por un milisegundo: 409 (la tarea cambió).

    Por qué importa: el 400 y el 409 se tratan distinto en el front (uno es un error de
    programación, el otro es "vuelve a cargar"); confundirlos esconde bugs o asusta al usuario.
    """
    with rechaza(status_code, texto):
        tareas._check_version(tarea(tareas), enviada)
