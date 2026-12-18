# coding: utf-8

"""Tareas: las formas (XML), `model.py` de addons y `Tareas.fields` de Sanic dicen lo mismo
(spec operaciones-013). Lo genérico (tres tipos, sin campos propios) se compara contra addons y
app.py; las solicitudes de apoyo son de la cuenta Chubb: su forma vive en modules (rama `chubb`) y su
clase en `operaciones_service.py` de sdk-modules-sanic.

Son pruebas estáticas: leen archivos y no importan ninguna clase. Los ids de la forma viven en tres
lugares (el XML, el `model.py` del módulo y el dict `fields` del backend) y cada uno se escribe a
mano; aquí se comparan. Corren en el back de addons, que monta los repos en /srv/repo/<repo>; fuera
del contenedor buscan los repos junto al de pruebas (el paraguas clave10-sdk). Si falta
lkf-sanic-apps se omiten las que leen app.py. Solo se leen archivos del propio repo (los XML de las
formas), no entrada de afuera: no hace falta un parser que blinde contra entidades externas.
"""

import ast
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from ..data.tareas_data import (
    ARCHIVOS_DE_CIERRE_EN_LA_FORMA,
    CAMPOS_PROPIOS_EN_LA_FORMA,
    ESTADOS_MX,
    MOTIVOS_DE_VIAJE,
    PRIORIDADES,
    TIPOS_BASE,
    TIPOS_DE_SOLICITUD,
    TIPOS_EN_LA_FORMA,
)

pytestmark = pytest.mark.back("addons")

FORMAS = ("lkf_addons", "addons", "operaciones", "items", "forms", "Operaciones")
# La forma de la cuenta Chubb: modules es un submódulo de addons (rama chubb).
FORMAS_CHUBB = ("modules", "operaciones", "items", "forms", "Operaciones")
SERVICIO_CHUBB = ("operaciones", "items", "scripts", "Operaciones", "operaciones_service.py")
APP_DE_SANIC = ("addons", "operaciones", "app.py")
RUTAS_DE_SANIC = ("addons", "operaciones", "routes.py")
PUENTE = ("operaciones", "items", "scripts", "Operaciones", "tareas_sdk.py")
# Repos que fuera del contenedor viven dentro de otro (el paraguas los trae como submódulos anidados).
ANIDADOS = {"sdk-modules-sanic": ("lkf-sanic-apps", "app", "modules")}
CAMPOS_DE_ESTADO = ("occurrence_state", "origin_state", "destination_state")
TIPOS_DE_LA_CONFIGURACION = [(llave, etiqueta) for llave, (etiqueta, _) in TIPOS_DE_SOLICITUD.items()]

# Cómo se llama en model.py cada campo de `Tareas.fields` (el backend usa nombres de la API en
# inglés; el módulo de addons, los de la forma). Un campo nuevo en `fields` o en model.py sin su
# renglón aquí falla la prueba: así nadie suma un id en un solo lugar.
NOMBRES_EN_MODEL = {
    "title": "tarea_titulo", "description": "tarea_descripcion", "due_date": "tarea_fecha_compromiso",
    "priority": "tarea_prioridad", "status": "tarea_estatus", "closed_at": "tarea_fecha_cierre",
    "photos": "tarea_fotos", "evidences": "tarea_evidencias", "comments": "tarea_comentarios",
    "comment_text": "tarea_comentario_texto", "comment_photos": "tarea_comentario_fotos",
    "comment_files": "tarea_comentario_archivos", "comment_author": "tarea_comentario_autor",
    "comment_user_id": "tarea_comentario_user_id", "comment_date": "tarea_comentario_fecha",
    "comment_type": "tarea_comentario_tipo", "origin_type": "tarea_origen_tipo",
    "origin_id": "tarea_origen_id", "type": "tarea_tipo", "root_cause": "tarea_causa_raiz",
    "taken_at": "tarea_tomada_en", "paused_since": "tarea_pausada_desde",
    "paused_seconds": "tarea_tiempo_pausado", "wait_reason": "tarea_motivo_espera",
    "next_review": "tarea_proxima_revision", "discard_reason": "tarea_motivo_descarte",
    "discard_justification": "tarea_justificacion_descarte", "closing_photos": "tarea_fotos_cierre",
    "comment_event": "tarea_comentario_evento", "comment_detail": "tarea_comentario_detalle",
    # Spec 013: los archivos con los que se cierra una solicitud (los campos propios de cada tipo
    # son de la cuenta que los usa y no están en model.py)
    "closing_files": "tarea_archivos_cierre",
}
# Lo mismo para las constantes de Configuración de Tareas de la clase.
CONSTANTES_DE_CONFIGURACION = {
    "CONFIG_ROLES_GROUP": "config_roles_supervisores",
    "ADMIN_FIELD": "config_rol_administrador",
    "ROLE_TYPE_FIELD": "config_rol_tipo",
    "ROLE_LOCATION_FIELD": "config_rol_ubicacion",
}
# Los ids de "Tipos habilitados" los lee la clase genérica pero solo los trae la forma de Chubb.
CONSTANTES_DE_TIPOS_HABILITADOS = ("CONFIG_TYPES_GROUP", "CONFIG_TYPE_FIELD", "CONFIG_PRIORITY_FIELD",
                                   "CONFIG_LOCATION_FIELD")


# ---- lectura de los archivos ----

def _carpeta(repo):
    """La carpeta de un repo: en el back de addons los repos van en /srv/repo/<repo>; fuera del
    contenedor, junto al repo de pruebas (<paraguas>/addons/test/sdk_testing/...)."""
    candidatas = [Path("/srv/repo") / repo]
    aqui = Path(__file__).resolve()
    if len(aqui.parents) > 6:
        candidatas.append(aqui.parents[6].joinpath(*ANIDADOS.get(repo, (repo,))))
    for carpeta in candidatas:
        if carpeta.is_dir():
            return carpeta
    pytest.skip(f"no se encontró el repo {repo}")


def _archivo(repo, *partes):
    ruta = _carpeta(repo).joinpath(*partes)
    if not ruta.is_file():
        pytest.skip(f"no se encontró {ruta}")
    return ruta


def _forma(nombre, chubb=False):
    """(raíz del XML, campos de la forma como dicts) de operaciones/.../<nombre>.xml: la genérica,
    de lkf_addons, o la de Chubb, de modules."""
    ruta = _archivo("addons", *(FORMAS_CHUBB if chubb else FORMAS), nombre)
    raiz = ET.parse(ruta).getroot()
    items = raiz.find("form_pages").find("item").find("page_fields").findall("item")
    campos = []
    for item in items:
        grupo = item.find("group")
        opciones = item.find("options")
        campos.append({
            "id": item.findtext("field_id"),
            "tipo": item.findtext("field_type"),
            "etiqueta": item.findtext("label"),
            "requerido": item.findtext("required") == "True",
            "grupo": grupo.findtext("group_id") if grupo is not None and len(grupo) else None,
            "predeterminado": item.findtext("default_value") or None,
            "opciones": ([(o.findtext("value"), o.findtext("label")) for o in opciones.findall("item")]
                         if opciones is not None else []),
        })
    return raiz, campos


def _por_id(campos):
    return {campo["id"]: campo for campo in campos}


def _constantes_de_la_clase():
    """Las asignaciones literales del cuerpo de `class Tareas` de Sanic (fields, ESTADOS, PRIORITIES,
    CONFIG_*...). Las que no son literales (listas por comprensión, re.compile) no entran."""
    arbol = ast.parse(_archivo("lkf-sanic-apps", *APP_DE_SANIC).read_text(encoding="utf-8"))
    clase = next(nodo for nodo in arbol.body if isinstance(nodo, ast.ClassDef) and nodo.name == "Tareas")
    valores = {}
    for nodo in clase.body:
        if isinstance(nodo, ast.Assign) and len(nodo.targets) == 1 and isinstance(nodo.targets[0], ast.Name):
            try:
                valores[nodo.targets[0].id] = ast.literal_eval(nodo.value)
            except ValueError:
                continue
    return valores


def _constantes_de_chubb():
    """Las constantes del cuerpo de `class Tareas` de operaciones_service.py (la subclase de Chubb),
    ya mezcladas con las genéricas donde dice `**TareasBase.X`. Las que no son literales (listas por
    comprensión, tablas que usan otros nombres de la clase) no entran."""
    base = _constantes_de_la_clase()
    arbol = ast.parse(_archivo("sdk-modules-sanic", *SERVICIO_CHUBB).read_text(encoding="utf-8"))
    clase = next(nodo for nodo in arbol.body if isinstance(nodo, ast.ClassDef) and nodo.name == "Tareas")
    valores = {}
    for nodo in clase.body:
        if not (isinstance(nodo, ast.Assign) and len(nodo.targets) == 1 and isinstance(nodo.targets[0], ast.Name)):
            continue
        valor = nodo.value
        try:
            if isinstance(valor, ast.Dict) and any(clave is None for clave in valor.keys):
                resultado = {}
                for clave, contenido in zip(valor.keys, valor.values):
                    if clave is None:  # `**TareasBase.X`
                        assert ast.unparse(contenido).startswith("TareasBase.")
                        resultado.update(base[contenido.attr])
                    else:
                        resultado[ast.literal_eval(clave)] = ast.literal_eval(contenido)
                valores[nodo.targets[0].id] = resultado
            else:
                valores[nodo.targets[0].id] = ast.literal_eval(valor)
        except (ValueError, KeyError):
            continue
    return valores


def _ids_de_model():
    """El dict de `self.f.update({...})` de model.py de addons."""
    arbol = ast.parse(_archivo("addons", "lkf_addons", "addons", "operaciones", "model.py").read_text(encoding="utf-8"))
    for nodo in ast.walk(arbol):
        if (isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Attribute) and nodo.func.attr == "update"
                and ast.unparse(nodo.func.value) == "self.f"):
            return ast.literal_eval(nodo.args[0])
    raise AssertionError("model.py ya no hace self.f.update({...}): ajusta esta prueba")


# ---- pruebas ----

@pytest.mark.unit
@pytest.mark.target("tareas.xml", "configuracion_de_tareas.xml")
@pytest.mark.parametrize("chubb", [False, True], ids=["generica", "chubb"])
@pytest.mark.parametrize("nombre", ["tareas.xml", "configuracion_de_tareas.xml"])
def test_las_formas_son_xml_validos_sin_ids_repetidos_y_con_la_version_al_dia(nombre, chubb):
    """
    Una forma que se toca se instala con `lkfaddons`, que compara su versión: `updated_at` y el
    número de `version:` de la descripción suben juntos. Además, ningún id de campo se repite (el
    instalador no lo avisa y la forma queda con dos campos que se pisan). Vale para la forma genérica
    y para la copia de Chubb (modules, que gana sobre la genérica en esa cuenta).

    Por qué importa: el XML se edita a mano o con scripts; un id repetido o una versión que no
    subió se descubre hasta que la cuenta no ve el campo nuevo.
    """
    raiz, campos = _forma(nombre, chubb)

    ids = [campo["id"] for campo in campos]
    assert len(ids) == len(set(ids)), {i for i in ids if ids.count(i) > 1}
    assert raiz.findtext("description") == f"version: {int(float(raiz.findtext('updated_at')))}"


@pytest.mark.unit
@pytest.mark.target("tareas.xml", "EXTRA_FIELDS")
def test_la_forma_generica_no_trae_campos_propios_solo_los_archivos_de_cierre():
    """
    Lo de un cliente no vive en lo genérico: la forma Tareas genérica no trae ninguno de los ocho
    campos propios de las solicitudes de apoyo, pero sí Archivos de cierre (que usa toda solicitud),
    opcional y sin grupo.

    Por qué importa: esos campos aparecerían en la forma de cualquier cuenta que instale el módulo.
    """
    _, campos = _forma("tareas.xml")
    por_id = _por_id(campos)
    ids = _constantes_de_chubb()["fields"]

    for llave in CAMPOS_PROPIOS_EN_LA_FORMA:
        assert ids[llave] not in por_id, llave
    llave, tipo, etiqueta = ARCHIVOS_DE_CIERRE_EN_LA_FORMA
    campo = por_id[ids[llave]]
    assert (campo["tipo"], campo["etiqueta"]) == (tipo, etiqueta)
    assert campo["requerido"] is False and campo["grupo"] is None


@pytest.mark.unit
@pytest.mark.target("tareas.xml", "EXTRA_FIELDS")
def test_los_campos_propios_estan_en_la_forma_de_chubb_opcionales_con_su_tipo_y_etiqueta_y_sin_grupo():
    """
    Spec 013: la forma Tareas de Chubb trae los ocho campos propios de los tipos de solicitud (con el
    id que su operaciones_service.py usa en `fields`) y Archivos de cierre. Todos son opcionales en la
    forma (el backend exige cada uno al tipo que lo lleva), de un tipo de campo conocido, con la
    etiqueta de la spec y fuera de cualquier grupo (un grupo los volvería listas).

    Por qué importa: un campo obligatorio en la forma impide crear los tipos base; uno dentro de un
    grupo cambia la forma de la respuesta y el backend ya no lo lee.
    """
    _, campos = _forma("tareas.xml", chubb=True)
    por_id = _por_id(campos)
    ids = _constantes_de_chubb()["fields"]

    esperados = {**CAMPOS_PROPIOS_EN_LA_FORMA, ARCHIVOS_DE_CIERRE_EN_LA_FORMA[0]: ARCHIVOS_DE_CIERRE_EN_LA_FORMA[1:]}
    for llave, (tipo, etiqueta) in esperados.items():
        campo = por_id[ids[llave]]
        assert (campo["tipo"], campo["etiqueta"]) == (tipo, etiqueta), llave
        assert campo["requerido"] is False and campo["grupo"] is None, llave


@pytest.mark.unit
@pytest.mark.target("tareas.xml", "ESTADOS", "TRIP_REASONS")
def test_los_tres_campos_de_estado_ofrecen_los_32_estados_en_orden_y_el_motivo_sus_tres_opciones():
    """
    Spec 013, "Campos nuevos": en la forma de Chubb, Estado de ocurrencia, Estado origen y Estado
    destino son `select` con los 32 estados de México, en el orden del Excel, y el valor es el nombre;
    Motivo de viaje es un `radio` con Trabajo, Personal y Otro. La lista del backend de Chubb
    (`ESTADOS`) es la misma.

    Por qué importa: si el XML y el backend dijeran estados distintos, una solicitud válida se
    rechazaría en LinkaForm (o una inválida pasaría).
    """
    _, campos = _forma("tareas.xml", chubb=True)
    por_id = _por_id(campos)
    constantes = _constantes_de_chubb()
    ids = constantes["fields"]

    assert list(constantes["ESTADOS"]) == ESTADOS_MX
    for llave in CAMPOS_DE_ESTADO:
        assert por_id[ids[llave]]["opciones"] == [(estado, estado) for estado in ESTADOS_MX], llave
    assert por_id[ids["trip_reason"]]["opciones"] == MOTIVOS_DE_VIAJE
    assert [tuple(opcion) for opcion in constantes["TRIP_REASONS"]] == MOTIVOS_DE_VIAJE


@pytest.mark.unit
@pytest.mark.target("tareas.xml", "TYPE_REGISTRY", "PRIORITIES")
def test_tipo_ofrece_en_la_generica_los_tres_base_y_en_chubb_los_siete_con_tarea_por_defecto():
    """
    Spec 013: el radio Tipo de la forma genérica tiene solo Tarea, Correctiva y Preventiva, y el de
    Chubb suma Investigación, Otro, Análisis de zona y Análisis carretero (el primero sigue siendo el
    valor por defecto), cada uno en el orden del registro de tipos de su clase; Prioridad conserva sus
    cuatro opciones en las dos.

    Por qué importa: el valor de Tipo es lo que LinkaForm acepta al guardar; uno que el backend
    ofrece y la forma no tiene hace fallar el alta de ese tipo.
    """
    generica, chubb = _constantes_de_la_clase(), _constantes_de_chubb()
    ids = generica["fields"]
    for esperados, constantes, forma in ((TIPOS_BASE, generica, _forma("tareas.xml")[1]),
                                         (TIPOS_EN_LA_FORMA, chubb, _forma("tareas.xml", chubb=True)[1])):
        por_id = _por_id(forma)
        assert por_id[ids["type"]]["opciones"] == esperados
        assert por_id[ids["type"]]["predeterminado"] == "tarea" and por_id[ids["type"]]["requerido"] is True
        assert [(llave, tipo["label"]) for llave, tipo in constantes["TYPE_REGISTRY"].items()] == esperados
        assert por_id[ids["priority"]]["opciones"] == PRIORIDADES
    assert [tuple(opcion) for opcion in generica["PRIORITIES"]] == PRIORIDADES


@pytest.mark.unit
@pytest.mark.target("fields", "tareas.xml")
def test_cada_id_de_fields_esta_en_model_py_con_el_mismo_valor_y_en_la_forma():
    """
    Los ids de la forma Tareas se escriben en `Tareas.fields` (Sanic) y en `self.f.update` de
    model.py (addons). Cada llave de `fields` tiene su nombre en model.py (tabla NOMBRES_EN_MODEL de
    esta prueba), con el mismo id, y ese id es un campo de tareas.xml. En sentido contrario, todo
    `tarea_*` de model.py es una llave de `fields`. Los ocho campos propios de Chubb no están en
    ninguno de los dos: su clase los suma a `fields` y su forma los trae.

    Por qué importa: un id sumado en un solo lugar no falla en ningún lado hasta que alguien guarda
    o lee ese campo en una cuenta.
    """
    _, campos = _forma("tareas.xml")
    ids_de_la_forma = {campo["id"] for campo in campos}
    fields = _constantes_de_la_clase()["fields"]
    en_model = _ids_de_model()

    assert set(fields) == set(NOMBRES_EN_MODEL), "falta o sobra un renglón en NOMBRES_EN_MODEL"
    for llave, id_de_campo in fields.items():
        assert en_model[NOMBRES_EN_MODEL[llave]] == id_de_campo, llave
        assert id_de_campo in ids_de_la_forma, llave
    assert {nombre for nombre in en_model if nombre.startswith("tarea_")} == set(NOMBRES_EN_MODEL.values())
    assert len(set(fields.values())) == len(fields), "dos llaves de `fields` con el mismo id"


@pytest.mark.unit
@pytest.mark.target("fields", "tareas.xml")
def test_la_clase_de_chubb_suma_a_fields_los_campos_propios_sin_pisar_ni_repetir_ids():
    """
    `fields` de la subclase de Chubb es el de la genérica más los ocho campos propios: ninguna llave
    de la genérica cambia de id, las ocho nuevas son las de EXTRA_FIELDS y ningún id se repite;
    todos están en la forma de Chubb.

    Por qué importa: una llave pisada o un id repetido haría leer o guardar un campo en el lugar de
    otro sin ningún error.
    """
    base, chubb = _constantes_de_la_clase()["fields"], _constantes_de_chubb()["fields"]
    _, campos = _forma("tareas.xml", chubb=True)

    assert {llave: chubb[llave] for llave in base} == base
    assert set(chubb) - set(base) == set(CAMPOS_PROPIOS_EN_LA_FORMA)
    assert len(set(chubb.values())) == len(chubb)
    assert set(chubb.values()) <= {campo["id"] for campo in campos}


@pytest.mark.unit
@pytest.mark.target("CONFIG_ROLES_GROUP", "configuracion_de_tareas.xml")
def test_la_configuracion_generica_trae_roles_supervisores_y_no_tipos_habilitados():
    """
    La Configuración de Tareas genérica trae solo lo de la spec 002 (Roles supervisores, Rol y
    Administrador), con los ids de la clase y de model.py; el grupo "Tipos habilitados" no está.

    Por qué importa: las cuentas sin solicitudes no deben ver una configuración de tipos que no usan.
    """
    _, campos = _forma("configuracion_de_tareas.xml")
    por_id = _por_id(campos)
    constantes = _constantes_de_la_clase()
    en_model = _ids_de_model()

    for constante, nombre_en_model in CONSTANTES_DE_CONFIGURACION.items():
        assert en_model[nombre_en_model] == constantes[constante], constante
        assert constantes[constante] in por_id, constante
    assert constantes["ROL_FIELD"] in por_id
    assert not any(constantes[constante] in por_id for constante in CONSTANTES_DE_TIPOS_HABILITADOS)
    assert "Tipos habilitados" not in {campo["etiqueta"] for campo in campos}
    assert not {nombre for nombre in en_model if nombre.startswith("config_tipo")}


@pytest.mark.unit
@pytest.mark.target("CONFIG_TYPES_GROUP", "CONFIG_TYPE_FIELD", "CONFIG_PRIORITY_FIELD", "configuracion_de_tareas.xml")
def test_la_configuracion_de_chubb_trae_tipos_habilitados_con_tipo_responsable_y_prioridad():
    """
    Spec 013, "Configuración por cuenta": la Configuración de Tareas de Chubb suma el grupo "Tipos
    habilitados", con un renglón por tipo de solicitud: Tipo (select obligatorio con los cuatro
    tipos), Responsable por defecto (el bloque del catálogo empleados, con sus cuatro subcampos) y
    Prioridad por defecto (radio con las cuatro prioridades, Media por defecto). Las constantes de la
    clase apuntan a esos ids; lo de la 002 (Roles supervisores, Rol y Administrador) sigue.

    Por qué importa: si el backend lee un id que la forma no tiene, la cuenta parece no tener tipos
    habilitados y nadie puede crear una solicitud.
    """
    _, campos = _forma("configuracion_de_tareas.xml", chubb=True)
    por_id = _por_id(campos)
    constantes = _constantes_de_la_clase()

    for constante in (*CONSTANTES_DE_CONFIGURACION, *CONSTANTES_DE_TIPOS_HABILITADOS):
        assert constantes[constante] in por_id, constante
    assert constantes["ROL_FIELD"] in por_id

    grupo = por_id[constantes["CONFIG_TYPES_GROUP"]]
    assert (grupo["tipo"], grupo["etiqueta"], grupo["grupo"]) == ("group", "Tipos habilitados", None)

    tipo = por_id[constantes["CONFIG_TYPE_FIELD"]]
    assert (tipo["tipo"], tipo["requerido"], tipo["grupo"]) == ("select", True, grupo["id"])
    assert tipo["opciones"] == TIPOS_DE_LA_CONFIGURACION

    prioridad = por_id[constantes["CONFIG_PRIORITY_FIELD"]]
    assert (prioridad["tipo"], prioridad["grupo"], prioridad["predeterminado"]) == ("radio", grupo["id"], "media")
    assert prioridad["opciones"] == PRIORIDADES

    # El responsable por defecto es el bloque del catálogo empleados (su field_id es una plantilla
    # que el instalador cambia por el obj_id del catálogo) y trae los subcampos que el backend lee.
    en_el_grupo = [campo for campo in campos if campo["grupo"] == grupo["id"]]
    bloque = [campo for campo in en_el_grupo if campo["etiqueta"] == "Responsable por defecto"]
    assert len(bloque) == 1 and bloque[0]["tipo"] == "catalog"
    subcampos = {campo["id"] for campo in en_el_grupo}
    assert set(constantes["employee_fields"].values()) <= subcampos


def _llamadas(nodo):
    """Todas las llamadas (ast.Call) dentro de un nodo."""
    return [n for n in ast.walk(nodo) if isinstance(n, ast.Call)]


def _opciones_de_las_rutas():
    """{opción: {"lee": llaves del payload que lee la ruta, "pasa": parámetros que le da al servicio,
    "metodo": el método de Tareas al que llama}} de routes.py."""
    arbol = ast.parse(_archivo("lkf-sanic-apps", *RUTAS_DE_SANIC).read_text(encoding="utf-8"))
    opciones = {}
    for funcion in ast.walk(arbol):
        if not isinstance(funcion, ast.AsyncFunctionDef):
            continue
        rutas = [d.args[0].value for d in funcion.decorator_list
                 if isinstance(d, ast.Call) and d.args and isinstance(d.args[0], ast.Constant)]
        if len(rutas) != 1:
            continue
        info = {"lee": set(), "pasa": set(), "metodo": None}
        for llamada in _llamadas(funcion):
            destino = llamada.func
            if (isinstance(destino, ast.Attribute) and destino.attr == "get" and llamada.args
                    and isinstance(llamada.args[0], ast.Constant) and isinstance(llamada.args[0].value, str)):
                origen = destino.value
                if (isinstance(origen, ast.Name) and origen.id == "p") or (
                        isinstance(origen, ast.Call) and getattr(origen.func, "id", "") == "_payload"):
                    info["lee"].add(llamada.args[0].value)
            if isinstance(destino, ast.Attribute) and ast.unparse(destino.value) == "tareas_service":
                info["metodo"], info["pasa"] = destino.attr, {k.arg for k in llamada.keywords}
                info["posicionales"] = len(llamada.args)
            if (isinstance(destino, ast.Attribute) and destino.attr == "to_thread" and llamada.args
                    and isinstance(llamada.args[0], ast.Attribute)
                    and ast.unparse(llamada.args[0].value) == "tareas_service"):
                info["metodo"], info["pasa"] = llamada.args[0].attr, {k.arg for k in llamada.keywords}
                info["posicionales"] = len(llamada.args) - 1
        opciones[rutas[0].lstrip("/")] = info
    return opciones


def _llaves_del_puente():
    """{opción: llaves que tareas_sdk.py manda a Sanic} (el dict `params` de cada dispatch; en
    update_tarea, el id y las llaves de la lista blanca)."""
    arbol = ast.parse(_archivo("sdk-modules-sanic", *PUENTE).read_text(encoding="utf-8"))
    llaves = {}
    for funcion in arbol.body:
        if not isinstance(funcion, ast.FunctionDef):
            continue
        for llamada in _llamadas(funcion):
            if not (isinstance(llamada.func, ast.Name) and llamada.func.id == "dispatch" and llamada.args):
                continue
            params = next((k.value for k in llamada.keywords if k.arg == "params"), None)
            if isinstance(params, ast.Dict):
                llaves[llamada.args[0].value] = {k.value for k in params.keys if isinstance(k, ast.Constant)}
            else:
                lista_blanca = {e.value for n in ast.walk(funcion) if isinstance(n, ast.For)
                                and isinstance(n.iter, ast.Tuple) for e in n.iter.elts}
                llaves[llamada.args[0].value] = {"id"} | lista_blanca
    return llaves


@pytest.mark.unit
@pytest.mark.target("routes", "tareas_sdk")
def test_las_rutas_y_el_puente_declaran_los_mismos_parametros_que_cada_metodo_de_tareas():
    """
    Hoy `routes.py` y `tareas_sdk.py` solo dejan pasar una lista blanca de parámetros: uno nuevo (como
    `extra`, `closing_files` o `requests_only` de la spec 013) que se declara en el método pero no en
    una de las dos capas llega vacío sin error. Esta prueba compara, por opción: lo que lee la ruta
    contra lo que manda el puente, y lo que la ruta le pasa al servicio contra los parámetros del
    método (que no sobre ni falte ninguno).

    Por qué importa: es el fallo más fácil de cometer al agregar un parámetro y el más callado: el front
    lo manda, nadie lo recibe y la función se comporta como si no hubiera llegado.
    """
    arbol = ast.parse(_archivo("lkf-sanic-apps", *APP_DE_SANIC).read_text(encoding="utf-8"))
    clase = next(n for n in arbol.body if isinstance(n, ast.ClassDef) and n.name == "Tareas")
    metodos = {m.name: [a.arg for a in m.args.args[1:]] for m in clase.body if isinstance(m, ast.FunctionDef)}
    rutas = _opciones_de_las_rutas()
    puente = _llaves_del_puente()

    assert rutas, "no se encontró ninguna ruta en routes.py: ajusta esta prueba"
    for opcion, info in rutas.items():
        parametros = metodos[info["metodo"]]
        recibe = info["pasa"] | set(parametros[:info.get("posicionales", 0)])
        assert recibe == set(parametros), (opcion, "la ruta no le pasa o le pasa de más al método")
        assert info["lee"] == puente[opcion], (opcion, "la ruta y el puente no leen lo mismo")
    assert set(puente) <= set(rutas), "el puente trae opciones sin ruta"
