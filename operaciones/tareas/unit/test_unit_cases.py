# coding: utf-8

"""Tareas: ciclo de vida (iniciar, pausar, reanudar, completar, descartar y reasignar), quién
puede hacer cada acción y control de versión (updated_at), sin tocar la cuenta.
Specs operaciones-001 y 002 (specs/operaciones/002-modelo-y-ciclo-de-vida.md).

Unitarios principales de la seccion (maximo 10) y sus C10_TRIGGERS:
./lkf test corre este archivo cuando cambia alguna funcion de C10_TRIGGERS.
La seccion solo existe en Sanic: los tests llevan back("sanic") y en addons
salen SKIPPED. Los demas unitarios (la tabla de transiciones, los permisos a
detalle, alta, edicion y comentarios) viven en los otros archivos de unit/ y se
corren a mano.
"""

import pytest

from ..data.tareas_data import (
    ACCIONES,
    AYER,
    CREADOR_ID,
    EMPLEADO_NUEVO,
    ESTATUS,
    ESTATUS_DONDE_APLICA,
    FOTO_SIN_HTTPS,
    FOTOS_CIERRE,
    ID_TAREA,
    JUSTIFICACION,
    MANANA,
    MOTIVO_DESCARTE,
    MOTIVO_ESPERA,
    OTRA_UBICACION,
    PERMISOS,
    RELACIONES,
    RESPONSABLE_ID,
    RESPONSABLE_NOMBRE,
    SUPERVISOR_ID,
    TRANSICIONES_VALIDAS,
    UBICACION,
    VERSION,
    VERSION_VIEJA,
)
from .helpers import SOLO_LECTURA, escritura, guardado, leer, mongo, quien, rechaza, reloj, renglones, tarea

pytestmark = pytest.mark.back("sanic")

C10_TRIGGERS = [
    "_acts", "_can", "_check_version", "_config_answers", "_config_roles", "_get_record", "_guard", "_is_request",
    "_not_supervisor", "_relation", "_save", "_scope", "_seconds_since", "_supervision", "_valid_evidences",
    "_valid_review", "add_comment", "complete_tarea", "create_tarea", "discard_tarea", "pause_tarea",
    "reassign_tarea", "resume_tarea", "start_tarea", "update_tarea",
]

# Acción del panel -> método del servicio.
METODO = {
    "start": "start_tarea",
    "pause": "pause_tarea",
    "resume": "resume_tarea",
    "complete": "complete_tarea",
    "discard": "discard_tarea",
    "reassign": "reassign_tarea",
}
CASOS_TRANSICION = [(accion, estatus) for accion in ACCIONES for estatus in ESTATUS]


@pytest.mark.unit
@pytest.mark.target("_guard", "_can")
@pytest.mark.parametrize(
    "accion,estatus", CASOS_TRANSICION, ids=[f"{a}-desde-{e}" for a, e in CASOS_TRANSICION]
)
def test_cada_accion_solo_se_puede_hacer_desde_los_estatus_que_la_spec_permite(
    tareas, mocker, accion, estatus
):
    """
    Spec 002, "Transiciones": iniciar solo desde Asignada; pausar desde Asignada o En progreso;
    reanudar solo desde En espera; completar solo desde En progreso; descartar y reasignar desde
    cualquier estatus abierto; Completada y Descartada son finales. Quien llama es supervisor, así
    que solo el estatus decide. Una transición válida pasa la guardia; cualquier otra se rechaza
    con 409 y no escribe.

    Por qué importa: si una acción se cuela desde un estatus que no le toca, el ciclo de vida se
    rompe (una tarea completada que vuelve a iniciarse, un tiempo pausado que no se cierra).
    """
    leer(tareas, mocker, tarea(tareas, estatus), quien(supervisor=True))

    if (accion, estatus) in TRANSICIONES_VALIDAS:
        assert tareas._guard(ID_TAREA, accion, VERSION)[2] == estatus
        return

    parche = escritura(tareas, mocker)
    with rechaza(409):
        getattr(tareas, METODO[accion])(id=ID_TAREA, updated_at=VERSION)
    parche.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("_can")
@pytest.mark.parametrize("relacion", list(PERMISOS))
def test_cada_relacion_hace_solo_lo_que_la_tabla_de_quien_puede_hacer_que_le_permite(tareas, relacion):
    """
    Spec 002, "Quién puede hacer qué": el creador, el responsable y el supervisor de la ubicación
    iniciar, pausar, reanudar, completar, reasignar y editar; descartar solo el supervisor; un
    tercero nada. `can` lo calcula el backend para que el front no repita estas reglas.

    Por qué importa: el panel solo muestra los botones que `can` permite; si `can` deja de
    coincidir con la tabla, aparecen acciones que el backend va a rechazar con 403 (o desaparecen
    las que sí debería ofrecer).
    """
    for accion, estatus in ESTATUS_DONDE_APLICA.items():
        puede = tareas._can(estatus, RELACIONES[relacion])
        assert puede[accion] == (accion in PERMISOS[relacion]), f"{relacion} / {accion}"


@pytest.mark.unit
@pytest.mark.target("_guard", "_not_supervisor", "_relation", "discard_tarea")
def test_solo_el_supervisor_de_la_ubicacion_puede_descartar_y_los_demas_reciben_403(tareas, mocker):
    """
    Spec 002, "Descartar": solo lo hace un supervisor de la ubicación de la tarea. El creador y el
    responsable reciben 403 aunque la tarea esté en un estatus que sí la admite; un supervisor de
    OTRA ubicación tampoco puede, ni uno con permiso de solo lectura en la ubicación de la tarea;
    el de la ubicación de la tarea, con escritura, sí. Si la cuenta no configuró roles
    supervisores, el mensaje lo dice.

    Por qué importa: descartar cierra la tarea para siempre sin pasar por el responsable; si
    cualquiera puede hacerlo, se pierde trabajo y el supervisor ya no controla qué se cancela.
    """
    parche = escritura(tareas, mocker)
    reloj(tareas, mocker)
    registro = tarea(tareas, "asignada")
    datos = {"discard_reason": MOTIVO_DESCARTE, "justification": JUSTIFICACION}

    # La cuenta aún no configura roles supervisores: el creador no puede y el mensaje dice qué falta.
    leer(tareas, mocker, registro, quien(user_id=CREADOR_ID))
    with rechaza(403, "Configura los roles supervisores de Tareas"):
        tareas.discard_tarea(id=ID_TAREA, updated_at=VERSION, **datos)

    # Ya hay un rol supervisor configurado: el responsable y un supervisor de otra ubicación no pueden.
    mongo(tareas, roles_supervisores=("Supervisor de Seguridad",))
    leer(tareas, mocker, registro, quien(user_id=RESPONSABLE_ID))
    with rechaza(403, "Solo un supervisor de la ubicación de la tarea"):
        tareas.discard_tarea(id=ID_TAREA, updated_at=VERSION, **datos)
    leer(tareas, mocker, registro, quien(user_id=SUPERVISOR_ID, supervisor=True, ubicaciones=(OTRA_UBICACION,)))
    with rechaza(403, "Solo un supervisor de la ubicación de la tarea"):
        tareas.discard_tarea(id=ID_TAREA, updated_at=VERSION, **datos)
    # Supervisa la ubicación de la tarea, pero con permiso de solo lectura: la ve y no la descarta.
    leer(tareas, mocker, registro, quien(user_id=SUPERVISOR_ID, supervisor=True, ubicaciones=(),
                                          alcance={UBICACION: SOLO_LECTURA}))
    with rechaza(403, "solo lectura"):
        tareas.discard_tarea(id=ID_TAREA, updated_at=VERSION, **datos)
    parche.assert_not_called()

    leer(tareas, mocker, registro, quien(user_id=SUPERVISOR_ID, supervisor=True))
    tareas.discard_tarea(id=ID_TAREA, updated_at=VERSION, **datos)
    parche.assert_called_once()


@pytest.mark.unit
@pytest.mark.target("pause_tarea", "_valid_review")
@pytest.mark.parametrize(
    "datos,texto",
    [
        ({"wait_reason": "", "next_review": MANANA}, "El motivo de espera es obligatorio."),
        ({"wait_reason": "porque_si", "next_review": MANANA}, "no es válido"),
        ({"wait_reason": MOTIVO_ESPERA, "next_review": ""}, "La próxima revisión es obligatoria."),
        ({"wait_reason": MOTIVO_ESPERA, "next_review": AYER}, "no puede ser anterior a hoy"),
        ({"wait_reason": MOTIVO_ESPERA, "next_review": "15/12/2026"}, "formato AAAA-MM-DD"),
    ],
    ids=["sin-motivo", "motivo-inventado", "sin-revision", "revision-de-ayer", "revision-mal-escrita"],
)
def test_pausar_sin_motivo_o_sin_proxima_revision_de_hoy_en_adelante_se_rechaza_sin_escribir(
    tareas, mocker, datos, texto
):
    """
    Spec 002, "Pausar": exige Motivo de espera (uno del catálogo) y Próxima revisión (AAAA-MM-DD,
    hoy o después). Falta uno, el motivo no existe o la revisión es de ayer o está mal escrita:
    400 con el texto que verá quien pausa, y la tarea no cambia.

    Por qué importa: una tarea En espera sin motivo ni fecha de revisión nadie la vuelve a mirar;
    es justo lo que la pausa con datos busca evitar.
    """
    parche = escritura(tareas, mocker)
    reloj(tareas, mocker)
    leer(tareas, mocker, tarea(tareas, "asignada"), quien())

    with rechaza(400, texto):
        tareas.pause_tarea(id=ID_TAREA, updated_at=VERSION, **datos)

    parche.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("discard_tarea")
@pytest.mark.parametrize(
    "datos,texto",
    [
        ({"discard_reason": "", "justification": JUSTIFICACION}, "El motivo de descarte es obligatorio."),
        ({"discard_reason": "no_me_gusta", "justification": JUSTIFICACION}, "no es válido"),
        ({"discard_reason": MOTIVO_DESCARTE, "justification": ""}, "La justificación es obligatoria."),
        ({"discard_reason": MOTIVO_DESCARTE, "justification": "   "}, "La justificación es obligatoria."),
    ],
    ids=["sin-motivo", "motivo-inventado", "sin-justificacion", "justificacion-en-blanco"],
)
def test_descartar_sin_motivo_o_sin_justificacion_se_rechaza_sin_escribir(tareas, mocker, datos, texto):
    """
    Spec 002, "Descartar": exige Motivo (uno del catálogo) y Justificación (texto). Sin alguno de
    los dos, un motivo inventado o una justificación en blanco: 400 y la tarea no cambia (quien
    llama es supervisor, así que lo único que falla son los datos).

    Por qué importa: descartar es definitivo; la justificación es lo único que le explica al
    creador y al responsable por qué su tarea desapareció del tablero.
    """
    parche = escritura(tareas, mocker)
    reloj(tareas, mocker)
    leer(tareas, mocker, tarea(tareas, "asignada"), quien(supervisor=True))

    with rechaza(400, texto):
        tareas.discard_tarea(id=ID_TAREA, updated_at=VERSION, **datos)

    parche.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("resume_tarea", "_seconds_since")
def test_reanudar_suma_la_pausa_al_tiempo_pausado_y_limpia_pausada_desde(tareas, mocker):
    """
    Spec 002, "Reanudar": suma lo que duró la pausa (ahora menos Pausada desde) a Tiempo pausado,
    limpia Pausada desde y regresa a En progreso; el motivo y la próxima revisión se conservan
    como dato de la última pausa. Aquí: pausada desde las 10:30, ahora son las 12:00 (5400 s) y ya
    llevaba 600 s de pausas anteriores -> 6000 s. El evento `reanudada` lleva los segundos.

    Por qué importa: Tiempo pausado es lo que la fase de métricas resta al tiempo de atención; si
    no suma (o pisa lo anterior), todas las tareas pausadas salen más lentas de lo que fueron.
    """
    f = tareas.fields
    reloj(tareas, mocker)
    parche = escritura(tareas, mocker)
    leer(tareas, mocker, tarea(
        tareas, "en_espera", paused_since="2026-12-11 10:30:00", paused_seconds=600,
        wait_reason=MOTIVO_ESPERA, next_review=MANANA,
    ), quien())

    res = tareas.resume_tarea(id=ID_TAREA, updated_at=VERSION)

    answers, remove = guardado(parche)
    assert answers[f["status"]] == "en_progreso"
    assert answers[f["paused_seconds"]] == 600 + 5400
    assert remove == [f["paused_since"]]
    assert f["wait_reason"] not in answers and f["next_review"] not in answers
    assert renglones(tareas, answers) == [{
        "evento": "reanudada",
        "tipo": "sistema",
        "texto": "Reanudada tras 1 h 30 min en espera",
        "detalle": {"segundos_pausada": 5400},
    }]
    assert res["status"] == "en_progreso"


@pytest.mark.unit
@pytest.mark.target("_check_version", "_guard")
@pytest.mark.parametrize(
    "operacion,estatus,datos",
    [
        ("start_tarea", "asignada", {}),
        ("pause_tarea", "asignada", {"wait_reason": MOTIVO_ESPERA, "next_review": MANANA}),
        ("resume_tarea", "en_espera", {}),
        ("complete_tarea", "en_progreso", {}),
        ("discard_tarea", "asignada", {"discard_reason": MOTIVO_DESCARTE, "justification": JUSTIFICACION}),
        ("reassign_tarea", "asignada", {"responsible": EMPLEADO_NUEVO["user_id"]}),
        ("update_tarea", "asignada", {"title": "Otro título"}),
        ("add_comment", "asignada", {"text": "Un comentario"}),
    ],
    ids=["iniciar", "pausar", "reanudar", "completar", "descartar", "reasignar", "editar", "comentar"],
)
def test_una_escritura_con_updated_at_viejo_se_rechaza_con_409_y_no_escribe(
    tareas, mocker, operacion, estatus, datos
):
    """
    Spec 002, "Control optimista": toda escritura (las seis acciones, editar y comentar) trae el
    `updated_at` que leyó. Si la tarea cambió desde entonces, 409 "La tarea cambió, vuelve a
    cargarla." y no escribe nada.

    Por qué importa: el servicio reescribe el registro completo; sin este control, quien tiene el
    panel abierto desde hace rato pisaría lo que otra persona hizo en medio (un comentario, un
    cambio de responsable) sin enterarse.
    """
    parche = escritura(tareas, mocker, roles_supervisores=())
    reloj(tareas, mocker)
    leer(tareas, mocker, tarea(tareas, estatus), quien(supervisor=True))

    with rechaza(409, "La tarea cambió, vuelve a cargarla."):
        getattr(tareas, operacion)(id=ID_TAREA, updated_at=VERSION_VIEJA, **datos)

    parche.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("start_tarea")
def test_iniciar_llena_tomada_en_solo_la_primera_vez(tareas, mocker):
    """
    Spec 002, "Iniciar": si Tomada en está vacía, se llena con la hora de ahora; si la tarea ya
    se había tomado (volvió a Asignada al reasignarse), conserva la primera. Deja el evento
    `iniciada` y regresa el estatus y la versión nueva.

    Por qué importa: Tomada en marca cuándo empezó realmente el trabajo; si cada reinicio la
    pisara, el tiempo de atención de las tareas reasignadas se mediría mal.
    """
    f = tareas.fields
    reloj(tareas, mocker)
    parche = escritura(tareas, mocker)

    leer(tareas, mocker, tarea(tareas, "asignada"), quien())
    res = tareas.start_tarea(id=ID_TAREA, updated_at=VERSION)
    answers, _ = guardado(parche)
    assert answers[f["status"]] == "en_progreso"
    assert answers[f["taken_at"]] == "2026-12-11 12:00:00"
    assert [r["evento"] for r in renglones(tareas, answers)] == ["iniciada"]
    assert res == {"id": ID_TAREA, "status": "en_progreso", "updated_at": "2026-12-11T17:31:00Z"}

    parche.reset_mock()
    leer(tareas, mocker, tarea(tareas, "asignada", taken_at="2026-12-10 09:15:00"), quien())
    tareas.start_tarea(id=ID_TAREA, updated_at=VERSION)
    answers, _ = guardado(parche)
    assert f["taken_at"] not in answers


@pytest.mark.unit
@pytest.mark.target("reassign_tarea")
@pytest.mark.parametrize(
    "estatus,queda",
    [("asignada", "asignada"), ("en_progreso", "asignada"), ("en_espera", "en_espera")],
    ids=["desde-asignada", "desde-en-progreso", "desde-en-espera"],
)
def test_reasignar_desde_en_progreso_regresa_a_asignada_y_en_los_demas_conserva_el_estatus(
    tareas, mocker, estatus, queda
):
    """
    Spec 002, "Reasignar": cambia al responsable de una tarea abierta. Desde En progreso regresa
    a Asignada (el nuevo responsable todavía no la toma); desde Asignada y En espera conserva el
    estatus. Deja el evento `reasignada` con quién era, quién es y en qué estatus quedó, y el
    comentario opcional como comentario de usuario.

    Por qué importa: una tarea que pasa a otra persona En progreso la haría parecer ya iniciada
    por alguien que ni sabe que la tiene.
    """
    f, e = tareas.fields, tareas.employee_fields
    reloj(tareas, mocker)
    parche = escritura(tareas, mocker)
    mocker.patch.object(tareas, "_valid_responsible", return_value=EMPLEADO_NUEVO)
    leer(tareas, mocker, tarea(tareas, estatus), quien())

    tareas.reassign_tarea(
        id=ID_TAREA, responsible=EMPLEADO_NUEVO["user_id"], comment="Pasa a Juan", updated_at=VERSION
    )

    answers, _ = guardado(parche)
    assert answers[f["status"]] == queda
    assert answers[tareas.emp_obj_id][e["user_id"]] == [EMPLEADO_NUEVO["user_id"]]
    assert answers[tareas.emp_obj_id][e["name"]] == EMPLEADO_NUEVO["name"]
    evento, comentario = renglones(tareas, answers)
    assert evento["evento"] == "reasignada" and evento["tipo"] == "sistema"
    assert evento["detalle"] == {
        "de": {"user_id": RESPONSABLE_ID, "name": RESPONSABLE_NOMBRE},
        "a": {"user_id": EMPLEADO_NUEVO["user_id"], "name": EMPLEADO_NUEVO["name"]},
        "estatus": queda,
    }
    assert (comentario["evento"], comentario["tipo"], comentario["texto"]) == ("comentario", "usuario", "Pasa a Juan")


@pytest.mark.unit
@pytest.mark.target("complete_tarea", "_valid_evidences")
def test_completar_sin_fotos_es_valido_con_fotos_las_guarda_y_una_url_sin_https_se_rechaza(tareas, mocker):
    """
    Spec 002, "Completar": las fotos de cierre y el comentario son opcionales. Sin fotos completa
    igual (Fecha cierre = ahora, evento `completada` con 0 fotos); con fotos las guarda en Fotos
    de cierre y el evento cuenta cuántas son; una evidencia cuya URL no es https se rechaza con 400.

    Por qué importa: completar sin foto debe seguir siendo posible (no todo trabajo se fotografía),
    pero las fotos que sí se suben no pueden perderse ni aceptar ligas que el panel no sabe abrir.
    """
    f = tareas.fields
    reloj(tareas, mocker)
    parche = escritura(tareas, mocker)
    leer(tareas, mocker, tarea(tareas, "en_progreso"), quien())

    tareas.complete_tarea(id=ID_TAREA, updated_at=VERSION)
    answers, _ = guardado(parche)
    assert answers[f["status"]] == "completada"
    assert answers[f["closed_at"]] == "2026-12-11 12:00:00"
    assert f["closing_photos"] not in answers
    assert renglones(tareas, answers)[0]["detalle"] == {"fotos": 0}

    parche.reset_mock()
    tareas.complete_tarea(id=ID_TAREA, closing_photos=FOTOS_CIERRE, updated_at=VERSION)
    answers, _ = guardado(parche)
    assert [foto["file_name"] for foto in answers[f["closing_photos"]]] == ["cierre-1.png", "cierre-2.png"]
    assert renglones(tareas, answers)[0]["detalle"] == {"fotos": 2}

    parche.reset_mock()
    with rechaza(400, "no tiene una URL válida"):
        tareas.complete_tarea(id=ID_TAREA, closing_photos=FOTO_SIN_HTTPS, updated_at=VERSION)
    parche.assert_not_called()
