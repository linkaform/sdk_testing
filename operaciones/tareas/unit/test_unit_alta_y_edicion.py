# coding: utf-8

"""Tareas: el alta (create_tarea) y la edición de los datos (update_tarea), con el catálogo de
áreas, las especialidades, los empleados y LinkaForm mockeados. Specs operaciones-002, "Alta" y
"Editar datos". Complementa test_unit_cases.py.
"""

import pytest

from ..data.tareas_data import (
    EMPLEADO_NUEVO,
    ID_TAREA,
    OTRA_UBICACION,
    RESPONSABLE_ID,
    RESPONSABLE_NOMBRE,
    UBICACION,
    VERSION,
)
from .helpers import escritura, guardado, leer, quien, rechaza, reloj, renglones, tarea

pytestmark = pytest.mark.back("sanic")

AREAS = {UBICACION: ["Andén 1", "Cuarto de bombas"], OTRA_UBICACION: ["Caseta 2"]}
# Lo mínimo que pide el alta: título, responsable, ubicación y prioridad.
ALTA = {
    "title": "Cambiar el sensor de la puerta",
    "responsible": EMPLEADO_NUEVO["user_id"],
    "priority": "alta",
    "location": UBICACION,
}


def alta_simulada(tareas, mocker):
    """Simula todo lo que sale a la red en el alta; regresa el mock que guarda en LinkaForm."""
    escritura(tareas, mocker)
    reloj(tareas, mocker)
    mocker.patch.object(tareas, "_valid_responsible", return_value=EMPLEADO_NUEVO)
    mocker.patch.object(tareas.Location, "get_areas_por_uso", return_value=AREAS)
    mocker.patch.object(tareas, "_specialties", return_value=["Eléctrico", "Mantenimiento"])
    tareas.lkf_api.get_metadata.return_value = {}
    tareas.lkf_api.post_forms_answers.return_value = {
        "status_code": 201, "json": {"id": ID_TAREA, "folio": "TA-00090"},
    }
    return tareas.lkf_api.post_forms_answers


@pytest.mark.unit
@pytest.mark.target("create_tarea")
def test_el_alta_nace_asignada_con_sus_datos_y_el_evento_creada(tareas, mocker):
    """
    Spec 002, "Alta": la tarea nace Asignada, con Origen = manual, Tiempo pausado en 0, el
    responsable (con Id de Usuario) en su bloque, la ubicación y el área en el bloque Lugar, la
    especialidad, la Fecha compromiso normalizada a AAAA-MM-DD HH:MM:SS y el evento `creada`
    con el tipo y el responsable. Regresa el id, el folio y la versión para encadenar escrituras.

    Por qué importa: es el registro que ven todas las pantallas; un campo que no se guarda (o se
    guarda con otro formato) aparece vacío en la lista, el panel y los filtros.
    """
    f, e, p = tareas.fields, tareas.employee_fields, tareas.place_fields
    guardar = alta_simulada(tareas, mocker)

    res = tareas.create_tarea(**{
        **ALTA, "title": "  Cambiar el sensor de la puerta  ", "description": "Se dañó",
        "due_date": "2026-12-18T14:30", "type_": "correctiva", "root_cause": "Llevaba semanas dañado",
        "area": "Andén 1", "specialty": "Eléctrico",
    })

    metadata = guardar.call_args.args[0]
    answers = metadata["answers"]
    assert metadata["properties"]["device_properties"]["Action"] == "create_tarea"
    assert answers[f["title"]] == "Cambiar el sensor de la puerta"
    assert answers[f["status"]] == "asignada" and answers[f["type"]] == "correctiva"
    assert answers[f["priority"]] == "alta" and answers[f["origin_type"]] == "manual"
    assert answers[f["paused_seconds"]] == 0
    assert answers[f["description"]] == "Se dañó" and answers[f["root_cause"]] == "Llevaba semanas dañado"
    assert answers[f["due_date"]] == "2026-12-18 14:30:00"
    assert answers[tareas.areas_obj_id] == {p["location"]: UBICACION, p["area"]: "Andén 1"}
    assert answers[tareas.specialties_cat["obj_id"]] == {tareas.specialty_fields["name"]: "Eléctrico"}
    assert answers[tareas.emp_obj_id][e["user_id"]] == [EMPLEADO_NUEVO["user_id"]]
    assert answers[tareas.emp_obj_id][e["name"]] == EMPLEADO_NUEVO["name"]
    assert renglones(tareas, answers) == [{
        "evento": "creada",
        "tipo": "sistema",
        "texto": "Tarea creada",
        "detalle": {
            "tipo": "correctiva",
            "responsable": {"user_id": EMPLEADO_NUEVO["user_id"], "name": EMPLEADO_NUEVO["name"]},
        },
    }]
    assert res == {"id": ID_TAREA, "folio": "TA-00090", "updated_at": "2026-12-11T17:31:00Z"}


@pytest.mark.unit
@pytest.mark.target("create_tarea", "_valid_place", "_valid_specialty", "_valid_datetime", "_valid_priority")
@pytest.mark.parametrize(
    "cambios,texto",
    [
        ({"title": "   "}, "El título es obligatorio."),
        ({"location": ""}, "La ubicación es obligatoria."),
        ({"location": "Narnia"}, 'La ubicación "Narnia" no existe.'),
        ({"area": "Sótano"}, 'El área "Sótano" no es de la ubicación "Planta Monterrey".'),
        ({"priority": ""}, "La prioridad es obligatoria."),
        ({"priority": "urgente"}, 'La prioridad "urgente" no es válida.'),
        ({"type_": "reunion"}, 'El tipo "reunion" no es válido.'),
        ({"specialty": "Magia"}, 'La especialidad "Magia" no existe o está inactiva.'),
        ({"due_date": "18/12/2026"}, "La fecha compromiso debe tener formato AAAA-MM-DD HH:MM."),
    ],
    ids=[
        "sin-titulo", "sin-ubicacion", "ubicacion-inexistente", "area-de-otra-ubicacion", "sin-prioridad",
        "prioridad-inventada", "tipo-inventado", "especialidad-inexistente", "fecha-mal-escrita",
    ],
)
def test_el_alta_sin_un_dato_obligatorio_o_con_uno_invalido_se_rechaza_sin_guardar(tareas, mocker, cambios, texto):
    """
    Spec 002, "Alta": son obligatorios el título, el responsable (con la key de Tareas), la
    ubicación y la prioridad; la ubicación debe existir en Áreas de las Ubicaciones y el área, si
    viene, ser de esa ubicación; el tipo, la prioridad y la especialidad deben ser de sus
    catálogos y la Fecha compromiso estar en AAAA-MM-DD HH:MM. Cualquier otra cosa: 400 con el texto
    que verá quien captura, y no se crea nada.

    Por qué importa: LinkaForm rechazaría el registro con un error genérico; aquí se le dice a la
    persona qué corregir, y una tarea sin ubicación quedaría fuera de la visibilidad por
    ubicación del supervisor.
    """
    guardar = alta_simulada(tareas, mocker)

    with rechaza(400, texto):
        tareas.create_tarea(**{**ALTA, **cambios})

    guardar.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("update_tarea")
@pytest.mark.parametrize("estatus", ["completada", "descartada"])
def test_una_tarea_cerrada_no_admite_editar_sus_datos(tareas, mocker, estatus):
    """
    Spec 002, "Editar datos": solo mientras la tarea está abierta (Asignada, En progreso o En
    espera). Una Completada o Descartada se queda como está: 409 aunque quien llama sea supervisor.

    Por qué importa: una tarea cerrada es el registro de lo que pasó; si se pudiera reescribir,
    las métricas y el Historial dejarían de ser confiables.
    """
    parche = escritura(tareas, mocker)
    leer(tareas, mocker, tarea(tareas, estatus), quien(supervisor=True))

    with rechaza(409, "no admite cambios"):
        tareas.update_tarea(id=ID_TAREA, title="Otro título", updated_at=VERSION)

    parche.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("update_tarea")
def test_el_responsable_no_se_cambia_al_editar_sino_con_reasignar(tareas, mocker):
    """
    Spec 002: editar la tarea con otro responsable se rechaza (400, "Reasignar"); mandar el mismo
    que ya tiene no estorba (el modal lo muestra de solo lectura).

    Por qué importa: cambiar al responsable implica ajustar el estatus y dejar el evento
    `reasignada`; con dos caminos para lo mismo, el Historial se desfasa.
    """
    parche = escritura(tareas, mocker)
    mocker.patch.object(tareas, "_employees", return_value=[
        {"user_id": RESPONSABLE_ID, "name": RESPONSABLE_NOMBRE}, EMPLEADO_NUEVO,
    ])
    leer(tareas, mocker, tarea(tareas, "asignada", title="Cambiar el sensor"), quien())

    with rechaza(400, "Reasignar"):
        tareas.update_tarea(id=ID_TAREA, responsible=EMPLEADO_NUEVO["user_id"], title="Otro", updated_at=VERSION)
    parche.assert_not_called()

    res = tareas.update_tarea(id=ID_TAREA, responsible=RESPONSABLE_ID, title="Otro", updated_at=VERSION)
    assert res["status"] == "asignada"
    parche.assert_called_once()


@pytest.mark.unit
@pytest.mark.target("update_tarea")
def test_editar_solo_cambia_lo_que_llega_distinto_y_deja_un_evento_con_los_campos(tareas, mocker):
    """
    Spec 002: solo cambia lo que llega y deja un evento `editada` con los campos que cambiaron
    (con su nombre en pantalla en el texto). Lo que llega igual no cuenta; un campo que se vacía
    se quita del registro; y si no cambió ninguno no escribe nada y regresa la versión actual.

    Por qué importa: guardar sin tocar nada no debe ensuciar el Historial ni subir la versión (y
    hacer que el panel de otra persona se vea desactualizado sin razón).
    """
    f = tareas.fields
    parche = escritura(tareas, mocker)
    leer(tareas, mocker, tarea(
        tareas, "asignada", title="Cambiar el sensor", priority="media", root_cause="Llevaba semanas dañado",
    ), quien())

    tareas.update_tarea(
        id=ID_TAREA, title="Cambiar el sensor y el cable", priority="media", description="", updated_at=VERSION,
    )
    answers, remove = guardado(parche)
    assert answers[f["title"]] == "Cambiar el sensor y el cable"
    assert f["priority"] not in answers and f["description"] not in answers and remove == []
    assert renglones(tareas, answers) == [{
        "evento": "editada", "tipo": "sistema", "texto": "Editada: Título", "detalle": {"campos": ["title"]},
    }]

    parche.reset_mock()
    tareas.update_tarea(id=ID_TAREA, root_cause="", updated_at=VERSION)
    answers, remove = guardado(parche)
    assert f["root_cause"] not in answers and remove == [f["root_cause"]]
    assert renglones(tareas, answers)[0]["texto"] == "Editada: Causa raíz"

    parche.reset_mock()
    res = tareas.update_tarea(id=ID_TAREA, title="Cambiar el sensor", priority="media", updated_at=VERSION)
    parche.assert_not_called()
    assert res == {"id": ID_TAREA, "status": "asignada", "updated_at": VERSION}


@pytest.mark.unit
@pytest.mark.target("update_tarea", "_valid_place")
def test_al_cambiar_de_ubicacion_el_area_anterior_se_quita(tareas, mocker):
    """
    Spec 002: el área es de una ubicación; si la edición cambia la ubicación y no manda un área
    nueva, el área anterior ya no corresponde y se quita (la nueva ubicación se valida contra
    Áreas de las Ubicaciones). Los campos que cambiaron son Ubicación y Área.

    Por qué importa: una tarea en Planta Durango con el área "Andén 1" de Monterrey aparecería en
    los filtros de un área que no es suya.
    """
    f, p = tareas.fields, tareas.place_fields
    parche = escritura(tareas, mocker)
    mocker.patch.object(tareas.Location, "get_areas_por_uso", return_value=AREAS)
    leer(tareas, mocker, tarea(tareas, "asignada", area="Andén 1"), quien())

    tareas.update_tarea(id=ID_TAREA, location=OTRA_UBICACION, updated_at=VERSION)

    answers, _ = guardado(parche)
    assert answers[tareas.areas_obj_id] == {p["location"]: OTRA_UBICACION}
    assert renglones(tareas, answers)[0]["detalle"] == {"campos": ["location", "area"]}

    parche.reset_mock()
    with rechaza(400, 'El área "Caseta 2" no es de la ubicación "Planta Monterrey".'):
        tareas.update_tarea(id=ID_TAREA, area="Caseta 2", updated_at=VERSION)
    parche.assert_not_called()
    assert f["title"] not in answers
