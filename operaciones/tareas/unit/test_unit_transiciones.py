# coding: utf-8

"""Tareas: la tabla de transiciones, el texto con que se rechaza una acción fuera de lugar y el
orden de las validaciones de la guardia (visible -> permiso -> versión -> estatus).
Specs operaciones-002. Complementa test_unit_cases.py, que prueba cada transición.
"""

import pytest

from ..data.tareas_data import (
    EXTRANO_ID,
    ID_TAREA,
    VERSION,
    VERSION_VIEJA,
)
from .helpers import escritura, leer, mongo, quien, rechaza, tarea

pytestmark = pytest.mark.back("sanic")


@pytest.mark.unit
@pytest.mark.target("_guard")
def test_la_tabla_de_transiciones_que_ve_el_front_coincide_con_lo_que_hacen_las_acciones(tareas):
    """
    TRANSITIONS es la única tabla de transiciones válidas (el front la recibe en
    get_tarea_options) y las acciones se definen aparte (ACTION_FROM: desde qué estatus aplica
    cada una; ACTION_TO: a dónde lleva). Las dos cosas deben decir lo mismo: cada transición de
    la tabla la hace alguna acción, y cada acción lleva a un estatus que la tabla permite.
    La única vuelta atrás es reasignar desde En progreso, que regresa a Asignada.

    Por qué importa: si alguien agrega una transición a una y no a la otra, el panel ofrecería
    (o escondería) algo que el backend contradice.
    """
    tabla = {(origen, destino) for origen, destinos in tareas.TRANSITIONS.items() for destino in destinos}
    por_accion = {
        (origen, destino)
        for accion, destino in tareas.ACTION_TO.items()
        for origen in tareas.ACTION_FROM[accion]
    }
    assert tabla == por_accion | {("en_progreso", "asignada")}
    assert not tareas.TRANSITIONS["completada"] and not tareas.TRANSITIONS["descartada"]
    assert set(tareas.TRANSITIONS) == {estatus for estatus, _ in tareas.STATUSES}


@pytest.mark.unit
@pytest.mark.target("_guard")
@pytest.mark.parametrize(
    "operacion,estatus,texto",
    [
        ("start_tarea", "en_progreso", "La tarea ya está En progreso."),
        ("pause_tarea", "en_espera", "La tarea ya está En espera."),
        ("resume_tarea", "en_progreso", "La tarea ya está En progreso."),
        ("complete_tarea", "completada", "La tarea ya está Completada."),
        ("discard_tarea", "descartada", "La tarea ya está Descartada."),
        ("start_tarea", "completada", "No se puede iniciar una tarea Completada."),
        ("resume_tarea", "asignada", "No se puede reanudar una tarea Asignada."),
        ("complete_tarea", "en_espera", "No se puede completar una tarea En espera."),
        ("discard_tarea", "completada", "No se puede descartar una tarea Completada."),
    ],
    ids=[
        "iniciar-ya-iniciada", "pausar-ya-pausada", "reanudar-ya-reanudada", "completar-ya-completada",
        "descartar-ya-descartada", "iniciar-completada", "reanudar-asignada", "completar-en-espera",
        "descartar-completada",
    ],
)
def test_una_accion_fuera_de_lugar_dice_por_que_se_rechaza(tareas, mocker, operacion, estatus, texto):
    """
    Cuando la tarea ya está en el estatus al que llevaría la acción ("ya está En progreso"), casi
    siempre es porque otra persona la movió y el panel estaba viejo; el texto lo dice. Si el
    estatus simplemente no admite la acción, dice "No se puede <verbo> una tarea <Estatus>".

    Por qué importa: el texto es lo único que ve el usuario cuando el botón que pulsó ya no aplica.
    """
    escritura(tareas, mocker)
    leer(tareas, mocker, tarea(tareas, estatus), quien(supervisor=True))

    with rechaza(409, texto):
        getattr(tareas, operacion)(id=ID_TAREA, updated_at=VERSION)


@pytest.mark.unit
@pytest.mark.target("_guard", "_get_record")
def test_la_guardia_valida_en_orden_visible_permiso_version_y_estatus(tareas, mocker):
    """
    Spec 002: el orden de las validaciones de una acción es: la tarea existe y es visible
    (404 o 403), quien llama puede hacerla (403), la versión (400 o 409) y el estatus (409). Aquí
    se prueba con la base mockeada: una tarea que no existe da 404 y un id mal escrito 400; un
    tercero da 403 aunque su versión sea vieja; descartar sin ser supervisor da 403 antes que 409
    por versión; con la versión vieja se avisa antes que del estatus; y con la versión al día
    sí se dice el estatus.

    Por qué importa: el orden decide qué error ve cada quien (y qué datos se filtran): un tercero
    no debe enterarse del estatus de una tarea que no puede ver.
    """
    registro = tarea(tareas, "completada")

    # No existe: la base no la regresa.
    escritura(tareas, mocker)
    tareas.cr.find_one.side_effect = None
    tareas.cr.find_one.return_value = None
    with rechaza(404, "No se encontró la tarea."):
        tareas._guard(ID_TAREA, "start", VERSION)
    with rechaza(400, "La tarea no es válida."):
        tareas._guard("no-es-un-id", "start", VERSION)

    # Existe, pero quien llama no es creador, responsable ni supervisor.
    tareas.cr.find_one.return_value = registro
    mocker.patch.object(tareas, "_actor", return_value=quien(user_id=EXTRANO_ID))
    with rechaza(403, "No tienes acceso a esta tarea."):
        tareas._guard(ID_TAREA, "start", VERSION_VIEJA)

    # La ve (es el creador), pero no puede descartar: 403 antes que la versión vieja.
    mongo(tareas)
    leer(tareas, mocker, registro, quien())
    with rechaza(403, "Solo un supervisor"):
        tareas._guard(ID_TAREA, "discard", VERSION_VIEJA)

    # Versión vieja y estatus que no la admite: se avisa de la versión.
    with rechaza(409, "La tarea cambió, vuelve a cargarla."):
        tareas._guard(ID_TAREA, "start", VERSION_VIEJA)
    # Versión al día: ahora sí el estatus.
    with rechaza(409, "No se puede iniciar una tarea Completada."):
        tareas._guard(ID_TAREA, "start", VERSION)
