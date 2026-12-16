# coding: utf-8

"""Tareas: qué puede hacer cada quien con una solicitud de apoyo (spec operaciones-013, "Permisos de una
solicitud"): el solicitante (quien solo la creó) edita sus datos mientras está Asignada y comenta, y no la
opera; el responsable y el supervisor, igual que con una tarea. Complementa test_unit_permisos.py.
"""

import pytest

from ..data.tareas_data import (
    ESTATUS,
    ESTATUS_DONDE_APLICA,
    ID_TAREA,
    INFORME_DE_CIERRE,
    OTRA_UBICACION,
    PERMISOS,
    PERMISOS_DE_SOLICITUD,
    PERMISOS_DEL_CREADOR_QUE_ADEMAS_ATIENDE,
    PUEDE_COMENTAR,
    RELACIONES,
    RELACIONES_DEL_CREADOR_QUE_ADEMAS_ATIENDE,
    RESPONSABLE_ID,
    UBICACION,
    VERSION,
)
from .helpers import escritura, guardado, leer, quien, rechaza, reloj, renglones
from .test_unit_solicitudes import AREAS, solicitud

pytestmark = pytest.mark.back("sanic")


@pytest.fixture
def tareas(tareas_chubb):
    """Las solicitudes de apoyo son de la cuenta Chubb: estas pruebas corren contra su clase."""
    return tareas_chubb

CAMBIOS_QUE_LE_TOCAN_A_QUIEN_ATIENDE = {
    "priority": "critica", "due_date": "2026-12-30", "root_cause": "Falta de seguimiento", "specialty": "Eléctrico",
}


@pytest.mark.unit
@pytest.mark.target("_can", "_requester_only")
@pytest.mark.parametrize("relacion", list(PERMISOS_DE_SOLICITUD))
def test_cada_relacion_hace_con_una_solicitud_solo_lo_que_la_tabla_de_permisos_le_permite(tareas, relacion):
    """
    Spec 013, "Permisos de una solicitud": el solicitante (quien solo es el creador) no inicia, pausa,
    reanuda, completa, reasigna ni descarta, y edita; el responsable inicia, pausa, reanuda, completa,
    reasigna y edita; el supervisor de la ubicación, además, descarta; el de solo lectura y un
    tercero, nada. Con una tarea de un tipo base la tabla es la de siempre: el creador hace todo
    menos descartar.

    Por qué importa: el panel solo muestra los botones que `can` permite; si el solicitante viera "Iniciar"
    en su solicitud, el backend lo rechazaría con 403 y la oficina creería que algo se rompió.
    """
    for accion, estatus in ESTATUS_DONDE_APLICA.items():
        puede = tareas._can(estatus, RELACIONES[relacion], "analisis_zona")
        assert puede[accion] == (accion in PERMISOS_DE_SOLICITUD[relacion]), f"{relacion} / {accion}"
        # Un tipo base, o sin tipo, no cambia: rige la tabla de la 002.
        for tipo in ("tarea", "correctiva", None):
            base = tareas._can(estatus, RELACIONES[relacion], tipo)
            assert base[accion] == (accion in PERMISOS[relacion]), f"{relacion} / {accion} / {tipo}"


@pytest.mark.unit
@pytest.mark.target("_can", "_requester_only")
@pytest.mark.parametrize("relacion", list(RELACIONES_DEL_CREADOR_QUE_ADEMAS_ATIENDE))
def test_quien_creo_la_solicitud_y_ademas_la_atiende_rige_por_esa_relacion(tareas, relacion):
    """
    Spec 013: "Si además es el responsable o supervisor de esa tarea, rigen esas relaciones". Quien
    creó la solicitud y la tiene a su cargo hace lo del responsable; quien la creó y es supervisor de su
    ubicación, lo del supervisor (también descarta); el supervisor de solo lectura que la creó sigue
    siendo solicitante.

    Por qué importa: Seguridad también captura solicitudes desde Tareas; una solicitud que se
    abre a sí misma no debe quedar sin poder atenderla.
    """
    rel = RELACIONES_DEL_CREADOR_QUE_ADEMAS_ATIENDE[relacion]
    for accion, estatus in ESTATUS_DONDE_APLICA.items():
        assert tareas._can(estatus, rel, "investigacion")[accion] == (
            accion in PERMISOS_DEL_CREADOR_QUE_ADEMAS_ATIENDE[relacion]), f"{relacion} / {accion}"


@pytest.mark.unit
@pytest.mark.target("_can")
def test_el_solicitante_edita_solo_mientras_la_solicitud_esta_asignada_y_comenta_en_cualquier_estatus(tareas):
    """
    Spec 013: el solicitante edita los datos de su solicitud solo en Asignada (en En progreso o En espera
    ya la está atendiendo Seguridad, y en Completada o Descartada está cerrada) y comenta en cualquier
    estatus. El responsable y el supervisor siguen editando mientras la tarea esté abierta.

    Por qué importa: si la oficina pudiera cambiar sus datos con el análisis ya en marcha, Seguridad
    estaría trabajando sobre una solicitud distinta de la que empezó.
    """
    solicitante, responsable = RELACIONES["creador"], RELACIONES["ejecutor"]
    for estatus in ESTATUS:
        assert tareas._can(estatus, solicitante, "otro")["edit"] is (estatus == "asignada"), estatus
        assert tareas._can(estatus, solicitante, "otro")["comment"] is PUEDE_COMENTAR["creador"], estatus
        assert tareas._can(estatus, responsable, "otro")["edit"] is (estatus in ("asignada", "en_progreso", "en_espera")), estatus


@pytest.mark.unit
@pytest.mark.target("_guard", "_requester_denied", "start_tarea", "pause_tarea", "resume_tarea", "complete_tarea",
                    "reassign_tarea", "discard_tarea")
@pytest.mark.parametrize(
    "accion,datos",
    [
        ("start_tarea", {}),
        ("pause_tarea", {"wait_reason": "compras", "next_review": "2026-12-20"}),
        ("resume_tarea", {}),
        ("complete_tarea", {"closing_files": INFORME_DE_CIERRE}),
        ("reassign_tarea", {"responsible": RESPONSABLE_ID}),
        ("discard_tarea", {"discard_reason": "duplicada", "justification": "Ya existe"}),
    ],
    ids=["iniciar", "pausar", "reanudar", "completar", "reasignar", "descartar"],
)
def test_el_solicitante_recibe_403_al_operar_su_solicitud_sin_importar_el_estatus(tareas, mocker, accion, datos):
    """
    Spec 013: "Lo demás es 403 con un mensaje que lo explica". El solicitante no inicia, pausa,
    reanuda, completa, reasigna ni descarta su solicitud: 403, y no se escribe nada, aunque la
    solicitud esté en un estatus donde la acción no aplicaría (el permiso se revisa antes que el estatus).
    Descartarla es solo del supervisor, con su mensaje de siempre.

    Por qué importa: la oficina no es la que atiende la solicitud; si pudiera cerrarla o reasignarla se
    saltaría a Seguridad.
    """
    parche = escritura(tareas, mocker)
    reloj(tareas, mocker)
    texto = "Solo un supervisor" if accion == "discard_tarea" else "la atiende su responsable"
    for estatus in ("asignada", "en_progreso", "completada"):
        leer(tareas, mocker, solicitud(tareas, "investigacion", estatus), quien())
        with rechaza(403, texto):
            getattr(tareas, accion)(id=ID_TAREA, updated_at=VERSION, **datos)
    parche.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("start_tarea", "complete_tarea", "_guard")
def test_el_responsable_y_el_supervisor_si_operan_una_solicitud_y_quien_la_creo_y_la_atiende_tambien(tareas, mocker):
    """
    Spec 013: el responsable y el supervisor de la ubicación operan una solicitud como una tarea (aquí,
    iniciarla), y quien la creó y la tiene a su cargo también.

    Por qué importa: es la otra cara del 403 del solicitante: la restricción es por relación, no por tipo.
    """
    parche = escritura(tareas, mocker)
    reloj(tareas, mocker)
    registro = solicitud(tareas, "investigacion")

    for actor in (quien(user_id=RESPONSABLE_ID), quien(user_id=20001, supervisor=True)):
        parche.reset_mock()
        leer(tareas, mocker, registro, actor)
        tareas.start_tarea(id=ID_TAREA, updated_at=VERSION)
        assert guardado(parche)[0][tareas.fields["status"]] == "en_progreso"

    # La creó quien además la tiene a su cargo.
    propia = solicitud(tareas, "investigacion", creador=RESPONSABLE_ID)
    parche.reset_mock()
    leer(tareas, mocker, propia, quien(user_id=RESPONSABLE_ID))
    tareas.start_tarea(id=ID_TAREA, updated_at=VERSION)
    assert guardado(parche)[0][tareas.fields["status"]] == "en_progreso"


@pytest.mark.unit
@pytest.mark.target("update_tarea", "_can", "REQUESTER_LOCKED")
def test_el_solicitante_edita_sus_datos_en_asignada_pero_no_lo_que_define_quien_la_atiende(tareas, mocker):
    """
    Spec 013: el solicitante edita Oficina, los datos del tipo, la Descripción y los adjuntos; no la
    prioridad, la fecha compromiso, la causa raíz ni la especialidad, que define quien la atiende (403;
    si llegan iguales a lo guardado no cuentan). Quien la atiende sí los cambia.

    Por qué importa: si la oficina pudiera subirse la prioridad, cada solicitud se volvería "Crítica".
    """
    f = tareas.fields
    parche = escritura(tareas, mocker)
    mocker.patch.object(tareas.Location, "get_areas_por_uso", return_value=AREAS)
    mocker.patch.object(tareas, "_specialties", return_value=["Eléctrico"])
    solicitante = quien(ubicaciones=(UBICACION, OTRA_UBICACION))

    leer(tareas, mocker, solicitud(tareas, "investigacion"), solicitante)
    tareas.update_tarea(
        id=ID_TAREA, description="Se perdió la unidad y la carga", location=OTRA_UBICACION,
        extra={"affected": "Otro afectado"}, evidences=[{"name": "foto.pdf", "url": "https://f001.backblazeb2.com/foto.pdf"}],
        priority="alta", updated_at=VERSION,   # es la prioridad guardada: no cuenta como un cambio
    )
    answers, _ = guardado(parche)
    assert answers[f["description"]] == "Se perdió la unidad y la carga" and answers[f["affected"]] == "Otro afectado"
    assert answers[f["evidences"]][0]["file_name"] == "foto.pdf" and f["priority"] not in answers

    for campo, valor in CAMBIOS_QUE_LE_TOCAN_A_QUIEN_ATIENDE.items():
        parche.reset_mock()
        with rechaza(403, "lo define quien atiende la solicitud"):
            tareas.update_tarea(id=ID_TAREA, updated_at=VERSION, **{campo: valor})
        parche.assert_not_called()

    parche.reset_mock()
    leer(tareas, mocker, solicitud(tareas, "investigacion"), quien(user_id=RESPONSABLE_ID))
    tareas.update_tarea(id=ID_TAREA, updated_at=VERSION, **CAMBIOS_QUE_LE_TOCAN_A_QUIEN_ATIENDE)
    answers, _ = guardado(parche)
    assert answers[f["priority"]] == "critica" and answers[f["root_cause"]] == "Falta de seguimiento"


@pytest.mark.unit
@pytest.mark.target("update_tarea", "_can")
@pytest.mark.parametrize(
    "estatus,texto",
    [("en_progreso", "La solicitud ya está En progreso: sus datos ya no se pueden editar"),
     ("en_espera", "La solicitud ya está En espera: sus datos ya no se pueden editar"),
     ("completada", "La tarea ya está Completada: no admite cambios"),
     ("descartada", "La tarea ya está Descartada: no admite cambios")],
    ids=["en-progreso", "en-espera", "completada", "descartada"],
)
def test_el_solicitante_no_edita_su_solicitud_una_vez_que_la_atienden_o_se_cierra(tareas, mocker, estatus, texto):
    """
    Spec 013: en En progreso o En espera, editar responde 409 al solicitante (con un mensaje que le dice
    que agregue un comentario); en Completada o Descartada, 409 como con cualquier tarea cerrada. El
    responsable sí puede editar una solicitud En progreso.

    Por qué importa: la oficina necesita saber por qué ya no puede cambiar sus datos y qué hacer en su lugar.
    """
    parche = escritura(tareas, mocker)
    leer(tareas, mocker, solicitud(tareas, "investigacion", estatus), quien())

    with rechaza(409, texto):
        tareas.update_tarea(id=ID_TAREA, description="Otra descripción", updated_at=VERSION)
    parche.assert_not_called()

    if estatus == "en_progreso":
        leer(tareas, mocker, solicitud(tareas, "investigacion", estatus), quien(user_id=RESPONSABLE_ID))
        tareas.update_tarea(id=ID_TAREA, description="Otra descripción", updated_at=VERSION)
        parche.assert_called_once()


@pytest.mark.unit
@pytest.mark.target("add_comment", "_can")
@pytest.mark.parametrize("estatus", ESTATUS)
def test_el_solicitante_comenta_su_solicitud_en_cualquier_estatus(tareas, mocker, estatus):
    """
    Spec 013: el solicitante comenta su solicitud siempre (es como le pide algo a Seguridad o le responde),
    también cerrada, y el comentario queda como suyo.

    Por qué importa: es el único canal que le queda a la oficina cuando ya no puede editar.
    """
    parche = escritura(tareas, mocker)
    reloj(tareas, mocker)
    leer(tareas, mocker, solicitud(tareas, "investigacion", estatus), quien())

    tareas.add_comment(id=ID_TAREA, text="¿Hay novedades?", updated_at=VERSION)

    answers, _ = guardado(parche)
    assert renglones(tareas, answers)[-1]["texto"] == "¿Hay novedades?"


@pytest.mark.unit
@pytest.mark.target("get_tarea", "_detail", "_can")
def test_el_detalle_de_una_solicitud_trae_can_segun_quien_la_ve(tareas, mocker):
    """
    Spec 013, "Rutas y opciones": `can` del detalle depende del tipo y de la relación: el solicitante ve
    solo `edit` y `comment` (en Asignada), el responsable ve todo lo que aplica a ese estatus.

    Por qué importa: es lo que el panel usa para mostrar los botones de la solicitud.
    """
    registro = solicitud(tareas, "investigacion", "asignada")

    como_solicitante = tareas._detail(registro, tareas._relation(registro, quien()))["can"]
    como_responsable = tareas._detail(registro, tareas._relation(registro, quien(user_id=RESPONSABLE_ID)))["can"]

    assert {accion for accion, puede in como_solicitante.items() if puede} == {"edit", "comment"}
    assert {accion for accion, puede in como_responsable.items() if puede} == {
        "start", "pause", "reassign", "edit", "comment"}
