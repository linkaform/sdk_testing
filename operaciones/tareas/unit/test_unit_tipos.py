# coding: utf-8

"""Tareas: el registro de tipos y campos propios (spec operaciones-013): qué tipos hay, qué campos
lleva cada juego y qué exige cada tipo, y que lo que Tareas ofrecía antes (los tipos base, las
llaves de facet y las etiquetas de edición) no cambió al sumarlo.
"""

from string import Formatter

import pytest

from ..data.tareas_data import (
    AREA,
    CAMPOS_PROPIOS_EN_LA_FORMA,
    EMPLEADO_NUEVO,
    ESTADOS_MX,
    ETIQUETAS_DE_EDICION,
    FACETS_DE_SIEMPRE,
    FACETS_PROPIOS,
    JUEGOS_DE_CAMPOS,
    MOTIVOS_DE_VIAJE,
    OBLIGATORIOS_POR_CAMPO,
    TIPOS_BASE,
    TIPOS_DE_SOLICITUD,
    UBICACION,
)
from .helpers import mongo, quien

pytestmark = pytest.mark.back("sanic")


@pytest.mark.unit
@pytest.mark.target("TYPES", "TYPE_REGISTRY", "get_tarea_options")
def test_los_tipos_que_ofrece_toda_cuenta_siguen_siendo_los_tres_base(tareas, mocker):
    """
    Spec 013: el registro trae los tipos de solicitud, pero `TYPES` sigue siendo solo los tres base, en
    su orden, y una cuenta sin "Tipos habilitados" ofrece en get_tarea_options solo esos (ahora con
    `request` en falso y sin campos propios) y ningún estado: los de solicitud los habilita cada cuenta
    en Configuración de Tareas.

    Por qué importa: es la promesa de que una cuenta sin "Tipos habilitados" ve lo mismo que antes.
    Si los de solicitud se colaran aquí, todas las cuentas los ofrecerían.
    """
    mocker.patch.object(tareas, "_actor", return_value=quien(supervisor=True))
    mocker.patch.object(tareas.Location, "get_areas_por_uso", return_value={UBICACION: [AREA]})
    mocker.patch.object(tareas, "_employees", return_value=[EMPLEADO_NUEVO])
    mocker.patch.object(tareas, "_specialties", return_value=["Eléctrico"])
    mongo(tareas)

    assert tareas.TYPES == TIPOS_BASE
    opciones = tareas.get_tarea_options()
    assert opciones["types"] == [
        {"value": valor, "label": etiqueta, "request": False, "fields": []} for valor, etiqueta in TIPOS_BASE]
    assert opciones["states"] == []


@pytest.mark.unit
@pytest.mark.target("FACET_KEYS", "EDIT_LABELS", "EXTRA_FIELDS")
def test_las_llaves_de_facet_y_las_etiquetas_de_edicion_de_siempre_no_cambian(tareas):
    """
    Spec 013, paso 1: `FACET_KEYS` y `EDIT_LABELS` salen del registro, pero conservan lo de siempre
    (las llaves en su orden y las etiquetas de lo que edita update_tarea). Lo que se suma son las
    llaves de facet que declaran los campos propios y la etiqueta de cada uno de ellos.

    Por qué importa: el front manda esas llaves de facet y el evento `editada` arma su texto con las
    etiquetas; un cambio aquí rompería filtros que ya funcionan o el Historial de las tareas.
    """
    assert tareas.FACET_KEYS[: len(FACETS_DE_SIEMPRE)] == FACETS_DE_SIEMPRE
    propias = {campo["facet"] for campo in tareas.EXTRA_FIELDS.values() if campo.get("facet")}
    assert set(tareas.FACET_KEYS) - set(FACETS_DE_SIEMPRE) == propias == set(FACETS_PROPIOS)

    for llave, etiqueta in ETIQUETAS_DE_EDICION.items():
        assert tareas.EDIT_LABELS[llave] == etiqueta, llave
    for llave, campo in tareas.EXTRA_FIELDS.items():
        assert campo["label"] and tareas.EDIT_LABELS[llave] == campo["label"], llave


@pytest.mark.unit
@pytest.mark.target("ESTADOS", "STATE_OPTIONS", "TRIP_REASONS")
def test_los_estados_son_los_32_del_excel_sin_repetir_y_los_motivos_de_viaje_los_tres_del_excel(tareas):
    """
    Spec 013, "Campos nuevos": los tres campos de estado ofrecen los 32 estados de México como
    `select` (una forma no puede repetir el catálogo `estados`), y el valor que se guarda es el
    nombre. El motivo de viaje ofrece Trabajo, Personal y Otro. La lista del backend es la única:
    el XML se genera de ella.

    Por qué importa: si el backend y el XML dijeran estados distintos, una solicitud válida se
    rechazaría en LinkaForm (o una inválida pasaría).
    """
    assert list(tareas.ESTADOS) == ESTADOS_MX
    assert len(set(tareas.ESTADOS)) == 32
    assert tareas.STATE_OPTIONS == [(estado, estado) for estado in ESTADOS_MX]
    assert tareas.TRIP_REASONS == MOTIVOS_DE_VIAJE


@pytest.mark.unit
@pytest.mark.target("TYPE_REGISTRY")
def test_el_registro_trae_los_tres_tipos_base_y_los_cuatro_de_solicitud_con_su_juego_y_su_titulo(tareas):
    """
    Spec 013, "Tipos": los tres base no son solicitud y no llevan juego de campos ni título
    derivado; los cuatro de solicitud (Investigación, Otro, Análisis de zona y Análisis carretero)
    sí, cada uno con su etiqueta, su juego (investigación o viaje) y un título derivado que solo usa
    la oficina y los campos de su juego.

    Por qué importa: el título de una solicitud lo arma el backend; una llave que no existe en su
    juego haría fallar el alta de ese tipo.
    """
    registro = tareas.TYPE_REGISTRY

    assert [llave for llave, tipo in registro.items() if not tipo["request"]] == [v for v, _ in TIPOS_BASE]
    for llave, _ in TIPOS_BASE:
        assert registro[llave]["fieldset"] is None and registro[llave]["title"] is None, llave

    assert {llave for llave, tipo in registro.items() if tipo["request"]} == set(TIPOS_DE_SOLICITUD)
    for llave, (etiqueta, juego) in TIPOS_DE_SOLICITUD.items():
        tipo = registro[llave]
        assert (tipo["label"], tipo["fieldset"]) == (etiqueta, juego), llave
        usadas = {nombre for _, nombre, _, _ in Formatter().parse(tipo["title"]) if nombre}
        assert usadas and usadas <= {"office", *JUEGOS_DE_CAMPOS[juego]}, llave


@pytest.mark.unit
@pytest.mark.target("EXTRA_FIELDS", "FIELDSETS")
def test_cada_campo_propio_esta_en_un_solo_juego_y_solo_lo_exigen_los_tipos_que_lo_llevan(tareas):
    """
    Spec 013, "Campos nuevos": investigación lleva Estado de ocurrencia, Siniestro y Afectado; viaje,
    Estado origen, Estado destino, Fecha inicio, Fecha término y Motivo. Cada campo está en un solo
    juego, es de un tipo de campo conocido (select, texto, fecha o radio) y lo exigen solo tipos de
    su juego: Investigación exige Estado de ocurrencia y Siniestro; Otro, nada; Análisis de zona y
    Análisis carretero, todos los de viaje. Los select y los radio traen sus opciones, sin repetir.

    Por qué importa: de esta tabla salen las validaciones del alta y el esquema que el front pinta;
    un campo exigido a un tipo que no lo lleva haría imposible crearlo.
    """
    assert {juego: list(campos) for juego, campos in tareas.FIELDSETS.items()} == JUEGOS_DE_CAMPOS
    en_juegos = [campo for campos in tareas.FIELDSETS.values() for campo in campos]
    assert len(en_juegos) == len(set(en_juegos)) and set(en_juegos) == set(tareas.EXTRA_FIELDS)

    assert set(tareas.EXTRA_FIELDS) == set(CAMPOS_PROPIOS_EN_LA_FORMA)
    for llave, campo in tareas.EXTRA_FIELDS.items():
        # Lo mismo que lleva la forma (test_unit_modelo.py lo compara con el XML).
        assert (campo["type"], campo["label"]) == CAMPOS_PROPIOS_EN_LA_FORMA[llave], llave
        assert set(campo["required"]) == OBLIGATORIOS_POR_CAMPO[llave], llave
        juego = next(nombre for nombre, campos in tareas.FIELDSETS.items() if llave in campos)
        tipos_del_juego = {tipo for tipo, (_, j) in TIPOS_DE_SOLICITUD.items() if j == juego}
        assert set(campo["required"]) <= tipos_del_juego, llave
        if campo["type"] == "select":
            assert campo["options"] == [(estado, estado) for estado in ESTADOS_MX], llave
        if campo["type"] == "radio":
            assert campo["options"] == MOTIVOS_DE_VIAJE, llave
