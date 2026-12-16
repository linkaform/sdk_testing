# coding: utf-8

"""Tareas: lo que ofrecen get_tarea_options y el buscador a cada llave de menú, quién puede crear qué
tipo, el filtro de Estado, la lista de solo solicitudes y el cierre con informe de las solicitudes
(spec operaciones-013). Complementa test_unit_solicitudes.py.
"""

import pytest

from ..data.tareas_data import (
    CREADOR_ID,
    EMPLEADO_NUEVO,
    ESTADOS_MX,
    FOTOS_CIERRE,
    FOTO_SIN_HTTPS,
    ID_TAREA,
    INFORME_DE_CIERRE,
    MOTIVOS_DE_VIAJE,
    RESPONSABLE_ID,
    RESPONSABLE_POR_DEFECTO,
    TIPOS_BASE,
    TIPOS_DE_SOLICITUD,
    TIPOS_HABILITADOS,
    UBICACION,
    VERSION,
)
from .helpers import escritura, guardado, leer, leer_de_la_base, mongo, quien, rechaza, reloj, renglones, tarea
from .test_unit_solicitudes import AREAS, CON_LA_KEY, alta, alta_de_solicitud, solicitud

pytestmark = pytest.mark.back("sanic")


@pytest.fixture
def tareas(tareas_chubb):
    """Las solicitudes de apoyo son de la cuenta Chubb: estas pruebas corren contra su clase."""
    return tareas_chubb

# Lo que dice cada tipo de solicitud que ofrece get_tarea_options de sus campos propios (con qué se
# pintan y si el tipo los exige), escrito aparte de app.py.
CAMPOS_DE_INVESTIGACION = [
    {"key": "occurrence_state", "label": "Estado de ocurrencia", "type": "select", "required": True, "source": "states"},
    {"key": "claim", "label": "Siniestro", "type": "text", "required": True},
    {"key": "affected", "label": "Afectado", "type": "text", "required": False},
]
# Otro lleva los mismos campos que Investigación, pero ninguno obligatorio.
CAMPOS_DE_OTRO = [{**campo, "required": False} for campo in CAMPOS_DE_INVESTIGACION]
CAMPOS_DE_VIAJE = [
    {"key": "origin_state", "label": "Estado origen", "type": "select", "required": True, "source": "states"},
    {"key": "destination_state", "label": "Estado destino", "type": "select", "required": True, "source": "states"},
    {"key": "trip_start", "label": "Fecha inicio de viaje", "type": "date", "required": True},
    {"key": "trip_end", "label": "Fecha término de viaje", "type": "date", "required": True},
    {"key": "trip_reason", "label": "Motivo de viaje", "type": "radio", "required": True,
     "options": [{"value": v, "label": l} for v, l in MOTIVOS_DE_VIAJE]},
]


def con_llaves(tareas, mocker, *llaves, usuario=CREADOR_ID):
    """Quién tiene cada key de menú: `usuario` (quien llama) solo las que se pidan; para la key de Tareas
    (`operaciones`), además, los empleados con acceso (CON_LA_KEY), que son los que pueden ser responsables."""
    con = {"operaciones": set(CON_LA_KEY), "solicitudes": set()}
    for llave in llaves:
        con[llave] = con[llave] | {usuario}
    mocker.patch.object(tareas, "_users_with_key", side_effect=lambda key=None: set(con.get(key or "operaciones", ())))


def opciones_de(tareas, mocker, *llaves, actor=None, tipos=TIPOS_HABILITADOS):
    """get_tarea_options de quien tiene esas llaves, con la cuenta configurada con esos tipos."""
    mongo(tareas, tipos=tipos)
    con_llaves(tareas, mocker, *llaves)
    mocker.patch.object(tareas, "_actor", return_value=actor or quien())
    mocker.patch.object(tareas.Location, "get_areas_por_uso", return_value=AREAS)
    mocker.patch.object(tareas, "_employees", return_value=[EMPLEADO_NUEVO, RESPONSABLE_POR_DEFECTO])
    mocker.patch.object(tareas, "_specialties", return_value=["Eléctrico", "Mantenimiento"])
    return tareas.get_tarea_options()


@pytest.mark.unit
@pytest.mark.target("get_tarea_options", "_type_option", "_types_for")
def test_las_opciones_ofrecen_a_cada_llave_los_tipos_que_le_tocan_con_el_esquema_de_sus_campos(tareas, mocker):
    """
    Spec 013, "Rutas y opciones": con la key de Tareas (`operaciones`), get_tarea_options ofrece los tres
    tipos base y los de solicitud que la cuenta habilitó; con solo la de Solicitudes, únicamente los
    de solicitud. Cada tipo trae si es solicitud y el esquema de sus campos propios (llave, etiqueta,
    tipo de campo, si el tipo lo exige y, en el radio, sus opciones; los select de estado remiten a
    `states`, que trae los 32). Los defaults de la cuenta solo se le muestran a un supervisor.

    Por qué importa: el front pinta el modal de lo que dice esta respuesta; si el esquema o los tipos no
    coincidieran con lo que el backend exige, el modal pediría de menos o de más.
    """
    base = [(valor, etiqueta, False, []) for valor, etiqueta in TIPOS_BASE]
    campos = {"investigacion": CAMPOS_DE_INVESTIGACION, "otro": CAMPOS_DE_OTRO,
              "analisis_zona": CAMPOS_DE_VIAJE, "analisis_carretero": CAMPOS_DE_VIAJE}
    solicitudes = [(valor, etiqueta, True, campos[valor]) for valor, (etiqueta, _) in TIPOS_DE_SOLICITUD.items()]
    resumen = lambda o: [(t["value"], t["label"], t["request"], t["fields"]) for t in o["types"]]

    con_las_dos = opciones_de(tareas, mocker, "operaciones", "solicitudes", actor=quien(supervisor=True))
    assert resumen(con_las_dos) == base + solicitudes
    assert con_las_dos["states"] == [{"value": e, "label": e} for e in ESTADOS_MX]
    assert [t["value"] for t in con_las_dos["types"] if "defaults" in t] == list(TIPOS_DE_SOLICITUD)
    assert con_las_dos["types"][3]["defaults"] == {
        "priority": "alta", "responsible": {"user_id": RESPONSABLE_POR_DEFECTO["user_id"],
                                            "name": RESPONSABLE_POR_DEFECTO["name"]}}
    assert con_las_dos["types"][6]["defaults"]["priority"] == "media"   # el renglón no trae prioridad
    assert [u["user_id"] for u in con_las_dos["users"]] == sorted(CON_LA_KEY)

    solo_tareas = opciones_de(tareas, mocker, "operaciones")
    assert resumen(solo_tareas) == base + solicitudes
    assert not any("defaults" in t for t in solo_tareas["types"])

    solo_solicitudes = opciones_de(tareas, mocker, "solicitudes")
    assert resumen(solo_solicitudes) == solicitudes
    assert solo_solicitudes["states"] and solo_solicitudes["users"] == [] and solo_solicitudes["specialties"] == []
    assert solo_solicitudes["locations"] == [UBICACION]

    sin_llave = opciones_de(tareas, mocker)
    assert resumen(sin_llave) == base + solicitudes


@pytest.mark.unit
@pytest.mark.target("get_tarea_options", "_types_enabled")
def test_una_cuenta_con_algunos_tipos_habilitados_solo_ofrece_esos_y_sus_estados(tareas, mocker):
    """
    Spec 013, "Configuración por cuenta": solo se ofrecen los tipos de solicitud que la cuenta habilitó;
    los estados viajan solo si se ofrece alguno, y una cuenta sin ninguno no los trae.

    Por qué importa: una cuenta que solo atiende análisis de zona no debe ver Investigación en su modal.
    """
    parcial = opciones_de(tareas, mocker, "operaciones", tipos=[TIPOS_HABILITADOS[2]])
    assert [t["value"] for t in parcial["types"]] == [v for v, _ in TIPOS_BASE] + ["analisis_zona"]
    assert len(parcial["states"]) == 32

    ninguno = opciones_de(tareas, mocker, "operaciones", tipos=[])
    assert [t["value"] for t in ninguno["types"]] == [v for v, _ in TIPOS_BASE] and ninguno["states"] == []


@pytest.mark.unit
@pytest.mark.target("create_tarea", "_valid_type", "_requests_only", "_caller_keys")
def test_quien_solo_tiene_la_key_de_solicitudes_crea_solicitudes_y_no_tareas_de_los_tipos_base(tareas, mocker):
    """
    Spec 013, "Llave de menú y pantalla Solicitudes": el backend hace cumplir la llave, porque hoy solo
    exige JWT. Con solo `solicitudes`, crear un tipo base se rechaza con 403 y no se guarda nada; crear
    una solicitud funciona. Con `operaciones` (con o sin la otra) o sin ninguna llave, como siempre.

    Por qué importa: si solo el front lo impidiera, cualquiera con la llave de Solicitudes podría crear
    tareas de Tareas llamando la API a mano.
    """
    guardar = alta_de_solicitud(tareas, mocker)
    con_llaves(tareas, mocker, "solicitudes")
    base = {"title": "Cambiar el sensor", "responsible": EMPLEADO_NUEVO["user_id"], "priority": "alta",
            "location": UBICACION}

    for tipo in ("tarea", "correctiva", "preventiva"):
        with rechaza(403, "solo puedes crear solicitudes"):
            tareas.create_tarea(**base, type_=tipo)
    with rechaza(400, 'El tipo "reunion" no es válido.'):
        tareas.create_tarea(**base, type_="reunion")
    guardar.assert_not_called()

    tareas.create_tarea(**alta("investigacion"))
    assert guardar.call_args.args[0]["answers"][tareas.fields["type"]] == "investigacion"

    for llaves in (("operaciones",), ("operaciones", "solicitudes"), ()):
        guardar.reset_mock()
        con_llaves(tareas, mocker, *llaves)
        tareas.create_tarea(**base, type_="correctiva")
        assert guardar.call_args.args[0]["answers"][tareas.fields["type"]] == "correctiva", llaves


@pytest.mark.unit
@pytest.mark.target("_get_record", "_requests_only")
def test_quien_solo_tiene_la_key_de_solicitudes_no_ve_las_tareas_de_los_tipos_base(tareas, mocker):
    """
    Spec 013: "Quien solo tiene `solicitudes` no entra a Tareas ni ve los tipos base". Aunque sea el
    creador de una tarea base (o supervise su ubicación), abrirla responde 403; una solicitud sí se
    abre. Quien tiene la key de Tareas abre ambas.

    Por qué importa: la pantalla Solicitudes comparte forma y script con Tareas; sin esto, una cuenta
    que reparte solo Solicitudes a las oficinas les mostraría el trabajo interno de mantenimiento.
    """
    base, pedida = tarea(tareas, "asignada", title="Cambiar el sensor"), solicitud(tareas)

    leer_de_la_base(tareas, mocker, base, quien())
    con_llaves(tareas, mocker, "solicitudes")
    with rechaza(403, "No tienes acceso a esta tarea."):
        tareas._get_record(ID_TAREA)
    leer_de_la_base(tareas, mocker, pedida, quien())
    con_llaves(tareas, mocker, "solicitudes")
    assert tareas._get_record(ID_TAREA)[0] is pedida

    leer_de_la_base(tareas, mocker, base, quien())
    con_llaves(tareas, mocker, "operaciones", "solicitudes")
    assert tareas._get_record(ID_TAREA)[0] is base


def lista_simulada(tareas, mocker, *llaves):
    """Deja lista la base para list_tareas y count_tareas; regresa la función que dice con qué filtro
    de tipo se buscó."""
    mongo(tareas, tipos=TIPOS_HABILITADOS)
    con_llaves(tareas, mocker, *llaves)
    reloj(tareas, mocker)
    mocker.patch.object(tareas, "_actor", return_value=quien())
    tareas.cr.count_documents.return_value = 0
    tareas.cr.find.return_value.sort.return_value.skip.return_value.limit.return_value = []
    clave = f"answers.{tareas.fields['type']}"
    return lambda: tareas.cr.count_documents.call_args.args[0].get(clave)


@pytest.mark.unit
@pytest.mark.target("list_tareas", "count_tareas", "_visible_match", "_only_requests")
def test_la_lista_y_los_conteos_se_limitan_a_solicitudes_si_el_front_lo_pide_o_la_llave_es_solo_solicitudes(
        tareas, mocker):
    """
    Spec 013, "Rutas y opciones": list_tareas y count_tareas aceptan `requests_only` (la pantalla
    Solicitudes) y entonces solo cuentan las tareas de los tipos de solicitud. Quien solo tiene la key
    de Solicitudes siempre queda así, lo pida o no. Sin eso, la búsqueda no filtra por tipo.

    Por qué importa: Tareas y Solicitudes leen los mismos registros; el filtro es lo que separa lo que
    cada pantalla muestra, y los conteos del buscador deben coincidir con lo que lista.
    """
    solo_solicitudes = {"$in": list(TIPOS_DE_SOLICITUD)}

    tipo_buscado = lista_simulada(tareas, mocker, "operaciones")
    tareas.list_tareas()
    assert tipo_buscado() is None
    tareas.list_tareas(requests_only=True)
    assert tipo_buscado() == solo_solicitudes
    tareas.list_tareas(requests_only="true")
    assert tipo_buscado() == solo_solicitudes
    tareas.count_tareas(candidates=[{"key": "status", "value": "asignada", "exact": True}])
    assert tipo_buscado() is None
    tareas.count_tareas(candidates=[{"key": "status", "value": "asignada", "exact": True}], requests_only=True)
    assert tipo_buscado() == solo_solicitudes

    tipo_buscado = lista_simulada(tareas, mocker, "solicitudes")
    tareas.list_tareas()
    assert tipo_buscado() == solo_solicitudes
    tareas.count_tareas(candidates=[{"key": "status", "value": "asignada", "exact": True}])
    assert tipo_buscado() == solo_solicitudes


@pytest.mark.unit
@pytest.mark.target("_facet_condition", "_facets_conditions", "FACET_KEYS")
def test_el_filtro_de_estado_busca_en_los_tres_estados_de_la_solicitud(tareas):
    """
    Spec 013, "Rutas y opciones": el facet `state` (Estado) encuentra las solicitudes cuyo estado de
    ocurrencia, de origen o de destino sea alguno de los elegidos (con exact, por valor; sin él,
    "contiene" sin distinguir mayúsculas).

    Por qué importa: Seguridad pregunta "qué hay en Nuevo León" sin importar si es dónde ocurrió el
    siniestro o a dónde viaja el equipo.
    """
    f = tareas.fields
    rutas = [f"answers.{f[n]}" for n in ("occurrence_state", "origin_state", "destination_state")]

    exacto = tareas._facets_conditions([{"key": "state", "values": ["Nuevo León", "Jalisco"], "exact": True}], "2026-12-11 12:00:00")
    assert exacto == [{"$or": [{ruta: {"$in": ["Nuevo León", "Jalisco"]}} for ruta in rutas]}]

    contiene = tareas._facets_conditions([{"key": "state", "values": ["nuevo"], "exact": False}], "2026-12-11 12:00:00")
    assert contiene == [{"$or": [{ruta: {"$regex": "nuevo", "$options": "i"}} for ruta in rutas]}]

    assert tareas._facets_conditions([{"key": "inventado", "values": ["x"]}], "2026-12-11 12:00:00") == []


@pytest.mark.unit
@pytest.mark.target("get_search_fields")
def test_el_buscador_ofrece_el_estado_y_los_tipos_de_quien_llama_y_a_las_oficinas_no_les_da_empleados(tareas, mocker):
    """
    Spec 013: en una cuenta con solicitudes el buscador suma Estado (con los 32) y el filtro de Tipo
    ofrece los tipos de quien llama; en una cuenta sin ellas queda como siempre. Quien solo tiene la
    key de Solicitudes no ve el catálogo de empleados ni de especialidades: su filtro de Responsable
    ofrece solo a los responsables por defecto de la cuenta y no hay filtro de Especialidad.

    Por qué importa: el filtro de Responsable de una oficina listaría a todos los empleados de la
    empresa si saliera del catálogo completo.
    """
    def campos(*llaves, tipos=TIPOS_HABILITADOS):
        mongo(tareas, tipos=tipos)
        con_llaves(tareas, mocker, *llaves)
        mocker.patch.object(tareas, "_actor", return_value=quien())
        mocker.patch.object(tareas, "_employees", return_value=[EMPLEADO_NUEVO, RESPONSABLE_POR_DEFECTO])
        mocker.patch.object(tareas, "_specialties", return_value=["Eléctrico"])
        tareas.cr.distinct.return_value = []
        return {c["key"]: c for c in tareas.get_search_fields()}

    con_tareas = campos("operaciones")
    assert [o["value"] for o in con_tareas["type"]["options"]] == [v for v, _ in TIPOS_BASE] + list(TIPOS_DE_SOLICITUD)
    assert [o["value"] for o in con_tareas["state"]["options"]] == ESTADOS_MX
    assert "specialty" in con_tareas
    assert [o["value"] for o in con_tareas["responsible"]["options"]] == [
        str(EMPLEADO_NUEVO["user_id"]), str(RESPONSABLE_POR_DEFECTO["user_id"])]

    sin_solicitudes = campos("operaciones", tipos=[])
    assert "state" not in sin_solicitudes
    assert [o["value"] for o in sin_solicitudes["type"]["options"]] == [v for v, _ in TIPOS_BASE]

    de_oficina = campos("solicitudes")
    assert [o["value"] for o in de_oficina["type"]["options"]] == list(TIPOS_DE_SOLICITUD)
    assert "specialty" not in de_oficina and "state" in de_oficina
    assert de_oficina["responsible"]["options"] == [
        {"value": str(RESPONSABLE_POR_DEFECTO["user_id"]), "label": RESPONSABLE_POR_DEFECTO["name"]}]


@pytest.mark.unit
@pytest.mark.target("complete_tarea")
def test_una_solicitud_se_completa_con_su_informe_y_el_evento_dice_cuantos_archivos_se_entregaron(tareas, mocker):
    """
    Spec 013, "Cierre con informe": Completar una solicitud pide al menos un archivo en Archivos de
    cierre (400 si no hay), que se guardan junto con las fotos de cierre, que siguen siendo opcionales.
    El evento `completada` anota cuántos archivos (y fotos) se entregaron. Una URL que no es https se
    rechaza.

    Por qué importa: el informe es lo que la oficina recibe de Seguridad; una solicitud cerrada sin él
    dejaría a quien la pidió sin respuesta.
    """
    f = tareas.fields
    reloj(tareas, mocker)
    parche = escritura(tareas, mocker)
    ejecutor = quien(user_id=RESPONSABLE_ID)
    leer(tareas, mocker, solicitud(tareas, "investigacion", "en_progreso"), ejecutor)

    for sin_informe in (None, []):
        with rechaza(400, "entrega el informe"):
            tareas.complete_tarea(id=ID_TAREA, closing_files=sin_informe, closing_photos=FOTOS_CIERRE, updated_at=VERSION)
    with rechaza(400, "La evidencia no tiene una URL válida."):
        tareas.complete_tarea(id=ID_TAREA, closing_files=FOTO_SIN_HTTPS, updated_at=VERSION)
    parche.assert_not_called()

    tareas.complete_tarea(id=ID_TAREA, closing_files=INFORME_DE_CIERRE, updated_at=VERSION)
    answers, _ = guardado(parche)
    assert answers[f["status"]] == "completada" and answers[f["closed_at"]] == "2026-12-11 12:00:00"
    assert answers[f["closing_files"]] == [{"file_name": "informe.pdf", "file_url": INFORME_DE_CIERRE[0]["url"]}]
    assert f["closing_photos"] not in answers
    assert renglones(tareas, answers)[0]["texto"] == "Tarea completada con 1 archivo de cierre"
    assert renglones(tareas, answers)[0]["detalle"] == {"fotos": 0, "archivos": 1}

    parche.reset_mock()
    tareas.complete_tarea(id=ID_TAREA, closing_files=INFORME_DE_CIERRE * 2, closing_photos=FOTOS_CIERRE, updated_at=VERSION)
    answers, _ = guardado(parche)
    assert len(answers[f["closing_photos"]]) == 2 and len(answers[f["closing_files"]]) == 2
    assert renglones(tareas, answers)[0]["texto"] == "Tarea completada con 2 fotos de cierre y 2 archivos de cierre"
    assert renglones(tareas, answers)[0]["detalle"] == {"fotos": 2, "archivos": 2}


@pytest.mark.unit
@pytest.mark.target("complete_tarea")
def test_una_tarea_base_se_completa_sin_informe_como_siempre(tareas, mocker):
    """
    Spec 013: el informe solo se exige a las solicitudes. Una tarea de un tipo base se completa sin
    archivos, con el mismo texto y detalle de antes (sin `archivos`), y si se mandan se guardan.

    Por qué importa: Tareas ya está en uso; cerrar una tarea no debe empezar a pedir un informe.
    """
    f = tareas.fields
    reloj(tareas, mocker)
    parche = escritura(tareas, mocker)
    leer(tareas, mocker, tarea(tareas, "en_progreso"), quien())

    tareas.complete_tarea(id=ID_TAREA, closing_photos=FOTOS_CIERRE, updated_at=VERSION)
    answers, _ = guardado(parche)
    assert renglones(tareas, answers)[0]["detalle"] == {"fotos": 2}
    assert renglones(tareas, answers)[0]["texto"] == "Tarea completada con 2 fotos de cierre"
    assert f["closing_files"] not in answers

    parche.reset_mock()
    tareas.complete_tarea(id=ID_TAREA, closing_files=INFORME_DE_CIERRE, updated_at=VERSION)
    answers, _ = guardado(parche)
    assert answers[f["closing_files"]][0]["file_name"] == "informe.pdf"
    assert renglones(tareas, answers)[0]["texto"] == "Tarea completada con 1 archivo de cierre"


@pytest.mark.unit
@pytest.mark.target("_may_use_account_jwt")
def test_la_credencial_de_la_cuenta_tambien_se_presta_a_quien_tiene_la_key_de_solicitudes(tareas, mocker):
    """
    Spec 013: el responsable por defecto de una solicitud se resuelve con el catálogo de empleados, que
    una oficina que solo tiene la key `solicitudes` puede no tener compartido; para que su solicitud no
    falle, esa lectura (que el servicio hace en su nombre y no le entrega) usa la credencial de la
    cuenta. Quien no tiene ninguna de las dos keys ni es administrador sigue sin ella.

    Por qué importa: sin esto, una oficina recibiría "el responsable ya no está en el catálogo" al pedir
    cualquier solicitud, aunque la configuración esté bien.
    """
    mocker.patch.object(tareas.Employee, "get_roles_usuario", return_value=["Guardia"])
    mongo(tareas)

    con_llaves(tareas, mocker, "solicitudes")
    assert type(tareas)._may_use_account_jwt(tareas) is True

    con_llaves(tareas, mocker)
    assert type(tareas)._may_use_account_jwt(tareas) is False
