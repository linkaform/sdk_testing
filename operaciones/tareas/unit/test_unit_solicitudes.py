# coding: utf-8

"""Tareas: las solicitudes de apoyo de Seguridad (spec operaciones-013), que son tareas de un tipo con
campos propios que cada cuenta habilita: el alta con sus defaults, la edición, lo que regresan la fila
y el detalle, y la configuración "Tipos habilitados". Complementa test_unit_alta_y_edicion.py.
"""

import pytest

from ..data.tareas_data import (
    EMPLEADO_NUEVO,
    ID_TAREA,
    INFORME_DE_CIERRE,
    JUEGOS_DE_CAMPOS,
    OTRA_UBICACION,
    RESPONSABLE_POR_DEFECTO,
    SOLICITUDES,
    TIPOS_BASE,
    TIPOS_DE_SOLICITUD,
    TIPOS_HABILITADOS,
    UBICACION,
    VERSION,
)
from .helpers import escritura, guardado, leer, mongo, quien, rechaza, reloj, renglones, tarea

pytestmark = pytest.mark.back("sanic")


@pytest.fixture
def tareas(tareas_chubb):
    """Las solicitudes de apoyo son de la cuenta Chubb: estas pruebas corren contra su clase."""
    return tareas_chubb

AREAS = {UBICACION: ["Andén 1", "Cuarto de bombas"], OTRA_UBICACION: ["Caseta 2"]}
CON_LA_KEY = {EMPLEADO_NUEVO["user_id"], RESPONSABLE_POR_DEFECTO["user_id"]}
PROPIOS = [nombre for juego in JUEGOS_DE_CAMPOS.values() for nombre in juego]


def alta_de_solicitud(tareas, mocker, *, tipos=TIPOS_HABILITADOS, actor=None, con_la_key=CON_LA_KEY):
    """Todo lo que sale a la red al dar de alta una solicitud, simulado: la configuración de Tareas con
    esos "Tipos habilitados", quien llama (por defecto, una oficina que solo es solicitante en
    UBICACION), los empleados y quién tiene la key de Tareas. Regresa el mock que guarda en LinkaForm."""
    escritura(tareas, mocker)
    mongo(tareas, tipos=tipos)
    reloj(tareas, mocker)
    mocker.patch.object(tareas, "_actor", return_value=actor or quien())
    mocker.patch.object(tareas, "_employees", return_value=[EMPLEADO_NUEVO, RESPONSABLE_POR_DEFECTO])
    mocker.patch.object(tareas, "_users_with_key", return_value=set(con_la_key))
    mocker.patch.object(tareas.Location, "get_areas_por_uso", return_value=AREAS)
    mocker.patch.object(tareas, "_specialties", return_value=["Eléctrico", "Mantenimiento"])
    tareas.lkf_api.get_metadata.return_value = {}
    tareas.lkf_api.post_forms_answers.return_value = {
        "status_code": 201, "json": {"id": ID_TAREA, "folio": "TA-00090"},
    }
    return tareas.lkf_api.post_forms_answers


def alta(tipo, **cambios):
    """Los datos de una solicitud de ese tipo, con `cambios` encima (lo que se le manda a create_tarea)."""
    return {"type_": tipo, "location": UBICACION, **SOLICITUDES[tipo]["datos"], **cambios}


def extra_de(tipo, **cambios):
    """Los datos propios de la solicitud de ese tipo, con `cambios` encima ('' vacía un dato)."""
    return {**SOLICITUDES[tipo]["datos"]["extra"], **cambios}


def solicitud(tareas, tipo="investigacion", estatus="asignada", **campos):
    """Registro de Mongo de una solicitud ya guardada (la de SOLICITUDES), con `campos` encima por su
    nombre en Tareas.fields."""
    datos = SOLICITUDES[tipo]["datos"]
    base = {"type": tipo, "title": SOLICITUDES[tipo]["titulo"], "description": datos["description"],
            "priority": SOLICITUDES[tipo]["prioridad"], **datos["extra"]}
    return tarea(tareas, estatus, **{**base, **campos})


@pytest.mark.unit
@pytest.mark.target("create_tarea", "_valid_extra", "_derive_title", "_types_enabled", "_default_responsible")
@pytest.mark.parametrize("tipo", list(TIPOS_DE_SOLICITUD))
def test_una_solicitud_nace_con_titulo_prioridad_y_responsable_de_la_configuracion_y_sus_datos_propios(
        tareas, mocker, tipo):
    """
    Spec 013, "Alta de una solicitud": quien captura manda Tipo, Oficina (la ubicación), los datos de
    su tipo y la descripción; el título sale de la plantilla del tipo, y la prioridad y el
    responsable, de "Tipos habilitados" (Media si ese renglón no trae prioridad). Nace Asignada, con
    Origen manual y el evento `creada` con el tipo y el responsable por defecto. Solo se guardan los
    datos propios que llegaron.

    Por qué importa: es lo que Seguridad ve y atiende; si el título, el responsable o la
    prioridad salieran mal, la solicitud caería con la persona o con la urgencia equivocada.
    """
    f, e = tareas.fields, tareas.employee_fields
    caso = SOLICITUDES[tipo]
    guardar = alta_de_solicitud(tareas, mocker)

    res = tareas.create_tarea(**alta(tipo))

    answers = guardar.call_args.args[0]["answers"]
    assert answers[f["title"]] == caso["titulo"]
    assert answers[f["type"]] == tipo and answers[f["status"]] == "asignada"
    assert answers[f["origin_type"]] == "manual" and answers[f["paused_seconds"]] == 0
    assert answers[f["priority"]] == caso["prioridad"]
    assert answers[f["description"]] == caso["datos"]["description"]
    assert answers[tareas.emp_obj_id][e["user_id"]] == [RESPONSABLE_POR_DEFECTO["user_id"]]
    assert answers[tareas.emp_obj_id][e["name"]] == RESPONSABLE_POR_DEFECTO["name"]
    assert answers[tareas.areas_obj_id] == {tareas.place_fields["location"]: UBICACION}
    assert {nombre for nombre in PROPIOS if f[nombre] in answers} == set(caso["datos"]["extra"])
    for nombre, valor in caso["datos"]["extra"].items():
        assert answers[f[nombre]] == valor, nombre
    assert renglones(tareas, answers) == [{
        "evento": "creada", "tipo": "sistema", "texto": "Tarea creada",
        "detalle": {"tipo": tipo, "responsable": {"user_id": RESPONSABLE_POR_DEFECTO["user_id"],
                                                  "name": RESPONSABLE_POR_DEFECTO["name"]}},
    }]
    assert res["id"] == ID_TAREA and res["folio"] == "TA-00090"


@pytest.mark.unit
@pytest.mark.target("create_tarea")
def test_quien_no_es_supervisor_no_elige_responsable_ni_prioridad_de_una_solicitud_y_un_supervisor_si(tareas, mocker):
    """
    Spec 013, "Alta de una solicitud": quien captura (la oficina) no escribe prioridad ni responsable:
    los pone la configuración. Si manda otros, se ignoran, y lo mismo la fecha compromiso, la causa
    raíz y la especialidad. Un supervisor (Seguridad dando de alta desde Tareas) sí puede elegirlos.

    Por qué importa: si cualquiera pudiera elegir al responsable o marcar la solicitud como Crítica,
    el reparto de Seguridad dejaría de ser suyo.
    """
    f, e = tareas.fields, tareas.employee_fields
    elegidos = {"responsible": EMPLEADO_NUEVO["user_id"], "priority": "critica", "due_date": "2026-12-30",
                "root_cause": "Falta de seguimiento", "specialty": "Eléctrico"}

    guardar = alta_de_solicitud(tareas, mocker)
    tareas.create_tarea(**alta("investigacion", **elegidos))
    answers = guardar.call_args.args[0]["answers"]
    assert answers[f["priority"]] == "alta"
    assert answers[tareas.emp_obj_id][e["user_id"]] == [RESPONSABLE_POR_DEFECTO["user_id"]]
    assert f["due_date"] not in answers and f["root_cause"] not in answers
    assert tareas.specialties_cat["obj_id"] not in answers

    guardar = alta_de_solicitud(tareas, mocker, actor=quien(supervisor=True))
    tareas.create_tarea(**alta("investigacion", **elegidos))
    answers = guardar.call_args.args[0]["answers"]
    assert answers[f["priority"]] == "critica"
    assert answers[tareas.emp_obj_id][e["user_id"]] == [EMPLEADO_NUEVO["user_id"]]
    assert answers[f["due_date"]] == "2026-12-30 23:59:59" and answers[f["root_cause"]] == "Falta de seguimiento"
    assert answers[tareas.specialties_cat["obj_id"]] == {tareas.specialty_fields["name"]: "Eléctrico"}

    guardar = alta_de_solicitud(tareas, mocker, actor=quien(supervisor=True))
    tareas.create_tarea(**alta("investigacion"))
    answers = guardar.call_args.args[0]["answers"]
    assert answers[f["priority"]] == "alta"
    assert answers[tareas.emp_obj_id][e["user_id"]] == [RESPONSABLE_POR_DEFECTO["user_id"]]


@pytest.mark.unit
@pytest.mark.target("create_tarea")
def test_el_titulo_de_una_solicitud_no_se_acepta_escrito(tareas, mocker):
    """
    Spec 013, "Alta de una solicitud": el título de una solicitud es el derivado de la tabla de Tipos,
    no uno escrito: si llega uno, 400 y no se crea nada. En un tipo base sigue siendo obligatorio.

    Por qué importa: el título derivado es lo que Seguridad lee en la lista; si cada oficina escribiera
    el suyo, dejaría de ser comparable y de salir de sus datos.
    """
    guardar = alta_de_solicitud(tareas, mocker)

    with rechaza(400, "lo arma el sistema"):
        tareas.create_tarea(**alta("investigacion", title="Mi título"))

    guardar.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("create_tarea", "_valid_type", "_types_enabled", "_offered_types")
@pytest.mark.parametrize(
    "tipos,tipo",
    [([], "investigacion"), ([TIPOS_HABILITADOS[0]], "analisis_zona")],
    ids=["la-cuenta-no-habilito-ninguno", "la-cuenta-solo-habilito-investigacion"],
)
def test_un_tipo_de_solicitud_que_la_cuenta_no_habilito_se_rechaza_diciendo_que_configurar(tareas, mocker, tipos, tipo):
    """
    Spec 013, "Configuración por cuenta": sin renglón en "Tipos habilitados" la cuenta no ofrece ese
    tipo: 400 con un mensaje que dice dónde habilitarlo, y no se crea nada. Sin ningún renglón la
    cuenta solo ofrece los tres tipos base, así que las demás cuentas no cambian.

    Por qué importa: es la promesa de que una cuenta sin la configuración se comporta como antes, y de
    que quien intente un tipo que no tiene sepa a quién pedírselo.
    """
    guardar = alta_de_solicitud(tareas, mocker, tipos=tipos)

    with rechaza(400, f'El tipo "{TIPOS_DE_SOLICITUD[tipo][0]}" no está habilitado en esta cuenta'):
        tareas.create_tarea(**alta(tipo))
    guardar.assert_not_called()

    assert tareas._offered_types() == TIPOS_BASE + [
        (t["tipo"], TIPOS_DE_SOLICITUD[t["tipo"]][0]) for t in tipos]


@pytest.mark.unit
@pytest.mark.target("create_tarea", "_default_responsible")
@pytest.mark.parametrize(
    "tipos,con_la_key,texto",
    [
        ([{"tipo": "investigacion", "prioridad": "alta"}], CON_LA_KEY, "no tiene responsable por defecto"),
        ([{"tipo": "investigacion", "responsable": {"user_id": 77777, "name": "Ya no está"}}], CON_LA_KEY,
         "ya no está en el catálogo de empleados con usuario"),
        ([{"tipo": "investigacion", "responsable": RESPONSABLE_POR_DEFECTO}], {EMPLEADO_NUEVO["user_id"]},
         "no tiene acceso a Tareas"),
    ],
    ids=["sin-responsable", "responsable-fuera-del-catalogo", "responsable-sin-la-key"],
)
def test_sin_un_responsable_por_defecto_que_pueda_recibirla_la_solicitud_no_se_crea(
        tareas, mocker, tipos, con_la_key, texto):
    """
    Spec 013, "Configuración por cuenta": un tipo sin responsable por defecto, con uno que ya no está
    en el catálogo de empleados con usuario, o que no tiene la key `operaciones` (no vería lo que se le
    asigne), no se puede crear: 400 con un mensaje que manda a Configuración de Tareas > Tipos
    habilitados, y no se guarda nada.

    Por qué importa: una solicitud sin responsable que la vea quedaría huérfana, y quien la capturó
    pensaría que Seguridad la recibió.
    """
    guardar = alta_de_solicitud(tareas, mocker, tipos=tipos, con_la_key=con_la_key)

    with rechaza(400, texto):
        tareas.create_tarea(**alta("investigacion"))

    guardar.assert_not_called()


CASOS_INVALIDOS = [
    ("investigacion", extra_de("investigacion", occurrence_state=""), {}, 400, "El estado de ocurrencia es obligatorio."),
    ("investigacion", extra_de("investigacion", claim="  "), {}, 400, "El siniestro es obligatorio."),
    ("investigacion", extra_de("investigacion", occurrence_state="Narnia"), {}, 400,
     'El estado de ocurrencia "Narnia" no es válido.'),
    ("analisis_zona", extra_de("analisis_zona", origin_state=""), {}, 400, "El estado de origen es obligatorio."),
    ("analisis_zona", extra_de("analisis_zona", destination_state=""), {}, 400, "El estado de destino es obligatorio."),
    ("analisis_zona", extra_de("analisis_zona", trip_start=""), {}, 400, "La fecha de inicio del viaje es obligatoria."),
    ("analisis_zona", extra_de("analisis_zona", trip_end=""), {}, 400, "La fecha de término del viaje es obligatoria."),
    ("analisis_zona", extra_de("analisis_zona", trip_reason=""), {}, 400, "El motivo del viaje es obligatorio."),
    ("analisis_zona", extra_de("analisis_zona", trip_reason="vacaciones"), {}, 400,
     'El motivo del viaje "vacaciones" no es válido.'),
    ("analisis_zona", extra_de("analisis_zona", origin_state="Nuevo Leon"), {}, 400,
     'El estado de origen "Nuevo Leon" no es válido.'),
    ("analisis_zona", extra_de("analisis_zona", trip_start="20/12/2026"), {}, 400,
     "La fecha de inicio del viaje debe tener formato AAAA-MM-DD."),
    ("analisis_carretero", extra_de("analisis_carretero", trip_start="2026-12-24"), {}, 400,
     "La fecha de término del viaje no puede ser anterior a la de inicio."),
    ("investigacion", extra_de("investigacion", origin_state="Jalisco"), {}, 400,
     "Estado origen no aplica al tipo Investigación."),
    ("analisis_zona", extra_de("analisis_zona", claim="SIN-1"), {}, 400, "Siniestro no aplica al tipo Análisis de zona."),
    ("otro", extra_de("otro", color="rojo"), {}, 400, 'El dato "color" no existe.'),
    ("otro", "no es un diccionario", {}, 400, "Los datos de la solicitud no son válidos."),
    ("otro", {}, {"description": "  "}, 400, "La descripción es obligatoria."),
    ("investigacion", extra_de("investigacion"), {"location": ""}, 400, "La ubicación es obligatoria."),
    ("investigacion", extra_de("investigacion"), {"location": OTRA_UBICACION}, 403,
     f'La ubicación "{OTRA_UBICACION}" no está en tu registro'),
]


@pytest.mark.unit
@pytest.mark.target("create_tarea", "_valid_extra", "_valid_option")
@pytest.mark.parametrize(
    "tipo,extra,otros,codigo,texto", CASOS_INVALIDOS,
    ids=["sin-estado", "sin-siniestro", "estado-fuera-de-la-lista", "sin-origen", "sin-destino", "sin-inicio",
         "sin-termino", "sin-motivo", "motivo-inventado", "estado-sin-acento", "fecha-mal-escrita",
         "termino-antes-del-inicio", "dato-de-otro-juego", "dato-de-viaje-en-zona-con-siniestro", "dato-inexistente",
         "datos-que-no-son-un-diccionario", "sin-descripcion", "sin-oficina", "oficina-que-no-es-suya"],
)
def test_una_solicitud_sin_un_dato_obligatorio_o_con_uno_invalido_se_rechaza_sin_guardar(
        tareas, mocker, tipo, extra, otros, codigo, texto):
    """
    Spec 013, "Campos nuevos": cada tipo exige lo suyo (Investigación, Estado de ocurrencia y Siniestro;
    los de viaje, estados, fechas y motivo; Otro, solo la descripción, que todas exigen), los estados y
    el motivo deben ser de su lista, las fechas AAAA-MM-DD y la de término no anterior a la de inicio.
    Un dato que no es del juego del tipo, o que no existe, se rechaza. La oficina debe ser una de las
    de quien captura (403). Cualquier otra cosa: el mensaje que verá quien captura y no se crea nada.

    Por qué importa: LinkaForm no sabe qué exige cada tipo (en la forma todo es opcional); si el
    backend no lo hace cumplir, llegarían solicitudes de viaje sin destino o sin fechas.
    """
    guardar = alta_de_solicitud(tareas, mocker)

    with rechaza(codigo, texto):
        tareas.create_tarea(**alta(tipo, extra=extra, **otros))

    guardar.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("create_tarea", "_valid_type")
def test_los_tipos_base_no_cambian_aunque_la_cuenta_tenga_tipos_habilitados(tareas, mocker):
    """
    Spec 013: un tipo base se crea como siempre, con su título, responsable y prioridad, sin consultar
    quién es el solicitante, y no admite datos de solicitud (400).

    Por qué importa: Tareas ya está en uso; habilitar las solicitudes en una cuenta no debe cambiar
    cómo se capturan las tareas de siempre.
    """
    guardar = alta_de_solicitud(tareas, mocker)
    mocker.patch.object(tareas, "_actor", side_effect=AssertionError("un tipo base no consulta quién es el solicitante"))
    base = {"title": "Cambiar el sensor de la puerta", "responsible": EMPLEADO_NUEVO["user_id"],
            "priority": "alta", "location": UBICACION, "type_": "correctiva"}

    tareas.create_tarea(**base)
    answers = guardar.call_args.args[0]["answers"]
    assert answers[tareas.fields["type"]] == "correctiva"
    assert answers[tareas.fields["title"]] == "Cambiar el sensor de la puerta"

    guardar.reset_mock()
    with rechaza(400, "no aplican a este tipo de tarea"):
        tareas.create_tarea(**base, extra={"claim": "SIN-1"})
    guardar.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("update_tarea", "_valid_extra", "_derive_title")
def test_editar_una_solicitud_cambia_sus_datos_recalcula_el_titulo_y_deja_el_evento_con_las_etiquetas(tareas, mocker):
    """
    Spec 013, "Permisos de una solicitud" y "Alta": el solicitante edita los datos de su solicitud
    (aquí, el siniestro y la oficina) y el título se recalcula con los datos nuevos. El evento
    `editada` nombra los campos con su etiqueta (Siniestro, Ubicación, Título). Lo que llega igual
    no cuenta.

    Por qué importa: si el título no se recalculara, Seguridad leería "Investigación · SIN-114" en
    una solicitud que ya es de otro siniestro; si el evento no nombrara el dato, el Historial diría
    "Editada:" sin decir qué.
    """
    f, p = tareas.fields, tareas.place_fields
    parche = escritura(tareas, mocker)
    mocker.patch.object(tareas.Location, "get_areas_por_uso", return_value=AREAS)
    actor = quien(ubicaciones=(UBICACION, OTRA_UBICACION))
    leer(tareas, mocker, solicitud(tareas), actor)

    tareas.update_tarea(id=ID_TAREA, extra={"claim": "SIN-2026-200", "occurrence_state": "Nuevo León"},
                        updated_at=VERSION)
    answers, remove = guardado(parche)
    assert answers[f["claim"]] == "SIN-2026-200" and f["occurrence_state"] not in answers
    assert answers[f["title"]] == f"Investigación · SIN-2026-200 · {UBICACION}" and remove == []
    assert renglones(tareas, answers)[0]["texto"] == "Editada: Siniestro, Título"
    assert renglones(tareas, answers)[0]["detalle"] == {"campos": ["claim", "title"]}

    parche.reset_mock()
    tareas.update_tarea(id=ID_TAREA, location=OTRA_UBICACION, updated_at=VERSION)
    answers, _ = guardado(parche)
    assert answers[tareas.areas_obj_id] == {p["location"]: OTRA_UBICACION}
    assert answers[f["title"]] == f"Investigación · SIN-2026-114 · {OTRA_UBICACION}"
    assert renglones(tareas, answers)[0]["detalle"] == {"campos": ["location", "title"]}

    parche.reset_mock()
    res = tareas.update_tarea(id=ID_TAREA, extra={"claim": "SIN-2026-114"}, updated_at=VERSION)
    parche.assert_not_called()
    assert res["id"] == ID_TAREA

    parche.reset_mock()
    tareas.update_tarea(id=ID_TAREA, extra={"affected": ""}, updated_at=VERSION)
    answers, remove = guardado(parche)
    assert remove == [f["affected"]] and f["title"] not in answers
    assert renglones(tareas, answers)[0]["texto"] == "Editada: Afectado"


@pytest.mark.unit
@pytest.mark.target("update_tarea", "_valid_extra")
@pytest.mark.parametrize(
    "tipo,cambios,codigo,texto",
    [
        ("investigacion", {"title": "Otro título"}, 400, "lo arma el sistema"),
        ("investigacion", {"type_": "otro"}, 400, "El tipo de una solicitud no se edita"),
        ("investigacion", {"type_": "correctiva"}, 400, "El tipo de una solicitud no se edita"),
        ("investigacion", {"extra": {"origin_state": "Jalisco"}}, 400, "Estado origen no aplica al tipo Investigación."),
        ("investigacion", {"extra": {"claim": ""}}, 400, "El siniestro es obligatorio."),
        ("investigacion", {"extra": {"occurrence_state": "Narnia"}}, 400,
         'El estado de ocurrencia "Narnia" no es válido.'),
        ("investigacion", {"description": ""}, 400, "La descripción es obligatoria."),
        ("investigacion", {"location": OTRA_UBICACION}, 403, "no está en tu registro"),
        ("analisis_zona", {"extra": {"trip_end": "2026-12-19"}}, 400,
         "La fecha de término del viaje no puede ser anterior a la de inicio."),
        ("analisis_zona", {"extra": {"trip_start": "2026-12-25"}}, 400,
         "La fecha de término del viaje no puede ser anterior a la de inicio."),
    ],
    ids=["titulo-escrito", "tipo-a-otro-solicitud", "tipo-a-uno-base", "dato-de-otro-juego", "vaciar-un-obligatorio",
         "estado-fuera-de-la-lista", "vaciar-la-descripcion", "oficina-que-no-es-suya", "termino-antes-del-inicio",
         "inicio-despues-del-termino"],
)
def test_en_una_solicitud_el_titulo_el_tipo_y_los_obligatorios_no_se_tocan_y_lo_demas_se_valida(
        tareas, mocker, tipo, cambios, codigo, texto):
    """
    Spec 013: el Tipo de una solicitud no se edita (cambiaría su juego de campos: se descarta y se
    captura otra) y su título lo arma el sistema; un dato de otro juego, un obligatorio vaciado, un
    estado fuera de la lista, la descripción vacía o una Oficina que no es de quien edita se
    rechazan, y las fechas se revisan contra las que la solicitud ya tiene (término no anterior al
    inicio, mande cualquiera de las dos). Nada de esto escribe.

    Por qué importa: una solicitud editada a medias (sin siniestro, de tipo distinto al de sus datos)
    sería ilegible para Seguridad.
    """
    parche = escritura(tareas, mocker)
    mocker.patch.object(tareas.Location, "get_areas_por_uso", return_value=AREAS)
    leer(tareas, mocker, solicitud(tareas, tipo), quien())

    with rechaza(codigo, texto):
        tareas.update_tarea(id=ID_TAREA, updated_at=VERSION, **cambios)

    parche.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("update_tarea")
def test_el_tipo_y_el_titulo_de_una_solicitud_se_aceptan_si_llegan_igual_y_una_tarea_base_no_admite_datos_propios(
        tareas, mocker):
    """
    Spec 013: un panel que devuelve tal cual el tipo y el título que leyó no es un cambio (se acepta y no
    cuenta). En una tarea base, los datos propios de una solicitud no aplican (400) y el tipo sigue
    cambiándose entre los tipos base.

    Por qué importa: el formulario de edición manda todo lo que muestra; rechazarlo por algo que no
    cambió dejaría la edición inservible.
    """
    f = tareas.fields
    parche = escritura(tareas, mocker)
    mocker.patch.object(tareas.Location, "get_areas_por_uso", return_value=AREAS)

    leer(tareas, mocker, solicitud(tareas), quien())
    res = tareas.update_tarea(id=ID_TAREA, type_="investigacion", title=SOLICITUDES["investigacion"]["titulo"],
                              description=SOLICITUDES["investigacion"]["datos"]["description"], updated_at=VERSION)
    parche.assert_not_called()
    assert res["id"] == ID_TAREA

    leer(tareas, mocker, tarea(tareas, "asignada", title="Cambiar el sensor", type="tarea"), quien())
    with rechaza(400, "no aplican a este tipo de tarea"):
        tareas.update_tarea(id=ID_TAREA, extra={"claim": "SIN-1"}, updated_at=VERSION)
    with rechaza(400, "El tipo de una solicitud no se edita"):
        tareas.update_tarea(id=ID_TAREA, type_="investigacion", updated_at=VERSION)
    parche.assert_not_called()

    tareas.update_tarea(id=ID_TAREA, type_="correctiva", updated_at=VERSION)
    answers, _ = guardado(parche)
    assert answers[f["type"]] == "correctiva"


@pytest.mark.unit
@pytest.mark.target("_row", "_detail", "_extra")
def test_la_fila_y_el_detalle_regresan_los_datos_propios_del_tipo_y_el_informe_de_cierre(tareas):
    """
    Spec 013, "Rutas y opciones": la fila y el detalle traen `extra` con los datos de su tipo (todos los
    del juego, con '' los que no tiene) y `{}` en los tipos base; el detalle trae además
    `closing_files` con el informe de cierre ({name, url}).

    Por qué importa: es lo que pintan la lista, el panel y la pantalla Solicitudes; un dato que no
    se lee del registro no se ve aunque esté guardado.
    """
    f = tareas.fields
    registro = solicitud(tareas, "analisis_zona", "completada",
                         closing_files=[{"file_name": "informe.pdf", "file_url": INFORME_DE_CIERRE[0]["url"]}])
    del registro["answers"][f["trip_reason"]]

    fila = tareas._row(registro)
    assert fila["type"] == "analisis_zona"
    assert fila["extra"] == {"origin_state": "Nuevo León", "destination_state": "Tamaulipas",
                             "trip_start": "2026-12-20", "trip_end": "2026-12-22", "trip_reason": ""}

    detalle = tareas._detail(registro, tareas._relation(registro, quien()))
    assert detalle["extra"] == fila["extra"]
    assert detalle["closing_files"] == INFORME_DE_CIERRE

    base = tarea(tareas, "asignada", title="Cambiar el sensor")
    assert tareas._row(base)["extra"] == {} and tareas._detail(base, tareas._relation(base, quien()))["closing_files"] == []

    otro = solicitud(tareas, "otro")
    assert tareas._row(otro)["extra"] == {"occurrence_state": "", "claim": "", "affected": "Proveedor Acme"}


@pytest.mark.unit
@pytest.mark.target("_types_enabled", "_config_answers")
def test_los_tipos_habilitados_salen_del_registro_mas_reciente_de_la_configuracion(tareas):
    """
    Spec 013, "Configuración por cuenta": de "Tipos habilitados" se toman los renglones de tipos de
    solicitud, con su responsable y su prioridad (Media si está vacía o no se entiende). Un renglón de
    un tipo base o desconocido no cuenta, y de un tipo repetido manda el primero. Sin registro o sin
    renglones la cuenta no habilita ninguno.

    Por qué importa: de aquí sale qué ofrece cada cuenta; leerlo mal ofrecería tipos que nadie
    configuró o escondería los que sí.
    """
    mongo(tareas)
    assert tareas._types_enabled() == {}

    mongo(tareas, roles_supervisores=["Supervisor de Seguridad"])
    assert tareas._types_enabled() == {}

    mongo(tareas, tipos=[
        {"tipo": "otro", "responsable": RESPONSABLE_POR_DEFECTO, "prioridad": "alta"},
        {"tipo": "otro", "responsable": EMPLEADO_NUEVO, "prioridad": "baja"},
        {"tipo": "tarea", "responsable": EMPLEADO_NUEVO},
        {"tipo": "reunion", "responsable": EMPLEADO_NUEVO},
        {"tipo": "analisis_zona"},
        {"tipo": "investigacion", "responsable": EMPLEADO_NUEVO, "prioridad": "urgentisima"},
    ])
    assert tareas._types_enabled() == {
        "otro": {"responsible": {"user_id": RESPONSABLE_POR_DEFECTO["user_id"], "name": RESPONSABLE_POR_DEFECTO["name"]},
                 "priority": "alta"},
        "analisis_zona": {"responsible": {"user_id": None, "name": ""}, "priority": "media"},
        "investigacion": {"responsible": {"user_id": EMPLEADO_NUEVO["user_id"], "name": EMPLEADO_NUEVO["name"]},
                          "priority": "media"},
    }


@pytest.mark.unit
@pytest.mark.target("_types_enabled", "_setup_for", "_config_records_answers")
def test_los_tipos_habilitados_se_resuelven_por_renglon_del_registro_mas_reciente_y_por_ubicacion(tareas):
    """
    Los renglones de "Tipos habilitados" se juntan de todos los registros de la configuración: para
    cada (tipo, ubicación) manda el del registro más reciente que lo tenga, así que quitar un tipo del
    último registro cae al anterior. Un renglón sin ubicación es genérico; con ubicación solo rige en
    esa, y gana sobre el genérico.

    Por qué importa: dos registros de configuración no se pisan completos, y un tipo puede tener otro
    responsable en una oficina sin repetirlo en todas.
    """
    mongo(tareas,
          tipos=[{"tipo": "otro", "responsable": EMPLEADO_NUEVO, "prioridad": "alta"},
                 {"tipo": "investigacion", "responsable": EMPLEADO_NUEVO, "prioridad": "baja",
                  "ubicacion": "OFI MEXICALI"}],
          registros_anteriores=[
              [{"tipo": "investigacion", "responsable": RESPONSABLE_POR_DEFECTO, "prioridad": "alta"},
               {"tipo": "otro", "responsable": RESPONSABLE_POR_DEFECTO, "prioridad": "baja"}]])
    enabled = tareas._types_enabled()

    # "otro" lo define el registro nuevo; "investigacion" genérico cae al registro anterior.
    assert enabled["otro"]["priority"] == "alta"
    assert enabled["investigacion"]["priority"] == "alta"
    assert enabled["investigacion"]["responsible"]["user_id"] == RESPONSABLE_POR_DEFECTO["user_id"]
    assert enabled["investigacion"]["locations"]["OFI MEXICALI"]["priority"] == "baja"
    assert "locations" not in enabled["otro"]

    # En su ubicación manda el renglón con ubicación; en cualquier otra, el genérico.
    assert tareas._setup_for(enabled["investigacion"], "OFI MEXICALI")["priority"] == "baja"
    assert tareas._setup_for(enabled["investigacion"], "OFI TIJUANA")["priority"] == "alta"


@pytest.mark.unit
@pytest.mark.target("_setup_for", "_types_enabled")
def test_un_tipo_con_renglones_solo_de_ubicacion_no_rige_en_otras(tareas):
    """
    Si un tipo solo trae renglones con ubicación, no tiene genérico: en esas ubicaciones rige, en las
    demás no está habilitado (_setup_for regresa None).

    Por qué importa: crear una solicitud en una oficina sin renglón no debe usar el responsable de otra.
    """
    mongo(tareas, tipos=[{"tipo": "analisis_zona", "responsable": EMPLEADO_NUEVO, "prioridad": "alta",
                          "ubicacion": "OFI MEXICALI"}])
    entry = tareas._types_enabled()["analisis_zona"]
    assert "responsible" not in entry
    assert tareas._setup_for(entry, "OFI MEXICALI")["priority"] == "alta"
    assert tareas._setup_for(entry, "OFI TIJUANA") is None
