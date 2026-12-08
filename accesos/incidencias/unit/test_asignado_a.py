# coding: utf-8

"""
2612-1774: una incidencia se asigna a un usuario del catálogo Usuarios
("Asignado a"). El front manda asignado_a_id; el back arma la respuesta del
catálogo (nombre, id y email). Como patch_forms_answers reemplaza el registro,
quien no manda el asignado (la app, un seguimiento) lo conserva. Cambiarlo es
un dato: solo quien la creó o un admin (2612-1773).
"""

import pytest

from .helpers import editar_simulado, seguimiento_simulado
from ..data.incidencias_data import (
    FOLIO_INCIDENCIA,
    INCIDENCIA_CON_FALLA,
    INCIDENCIA_ASIGNADA,
    INCIDENCIA_AJENA_ASIGNADA,
    USUARIO_ASIGNADO,
    OTRO_USUARIO_ID,
)

pytestmark = pytest.mark.back("sanic")


def _catalogo(acc, mocker):
    """Catálogo Usuarios con un solo usuario, como lo regresa search_catalog."""
    mf = acc.mf
    registro = {mf["nombre_usuario"]: USUARIO_ASIGNADO["nombre"], mf["id_usuario"]: USUARIO_ASIGNADO["id"],
                mf["email_visita_a"]: USUARIO_ASIGNADO["email"]}

    def buscar(catalog_id, mango_query={}, **kwargs):
        buscado = (mango_query.get("selector", {}).get("answers") or {}).get(mf["id_usuario"])
        return [registro] if buscado in (None, USUARIO_ASIGNADO["id"]) else []
    return mocker.patch.object(acc.lkf_api, "search_catalog", side_effect=buscar)


def _asignado(acc, answers):
    return answers.get(acc.incidence_fields["asignado_a_catalog"])


def _edicion(incidencia):
    return {k: v for k, v in incidencia.items() if k not in ("_id", "folio", "puede_editar")}


@pytest.mark.bug(1774)
def test_asignar_guarda_el_usuario_del_catalogo(accesos_no_api, mocker):
    """Al asignar se guarda el bloque del catálogo con nombre, id y email."""
    acc = accesos_no_api
    _catalogo(acc, mocker)
    mocks = editar_simulado(acc, mocker, antes=INCIDENCIA_CON_FALLA)

    acc.update_incidence({**_edicion(INCIDENCIA_CON_FALLA), "asignado_a_id": USUARIO_ASIGNADO["id"]}, FOLIO_INCIDENCIA)

    mf = acc.mf
    asignado = _asignado(acc, mocks["guardar"].call_args.args[0]["answers"])
    assert asignado[mf["nombre_usuario"]] == USUARIO_ASIGNADO["nombre"]
    assert asignado[mf["id_usuario"]] == [USUARIO_ASIGNADO["id"]]
    assert asignado[mf["email_visita_a"]] == [USUARIO_ASIGNADO["email"]]


@pytest.mark.bug(1774)
def test_editar_sin_mandar_el_asignado_lo_conserva(accesos_no_api, mocker):
    """La app y las ediciones que no traen el campo no borran a quien estaba asignado."""
    acc = accesos_no_api
    _catalogo(acc, mocker)
    mocks = editar_simulado(acc, mocker, antes=INCIDENCIA_ASIGNADA)

    acc.update_incidence({"estatus": "cerrado"}, FOLIO_INCIDENCIA)

    asignado = _asignado(acc, mocks["guardar"].call_args.args[0]["answers"])
    assert asignado[acc.mf["id_usuario"]] == [USUARIO_ASIGNADO["id"]]


@pytest.mark.bug(1774)
def test_quitar_el_asignado_deja_el_campo_vacio(accesos_no_api, mocker):
    acc = accesos_no_api
    _catalogo(acc, mocker)
    mocks = editar_simulado(acc, mocker, antes=INCIDENCIA_ASIGNADA)

    acc.update_incidence({**_edicion(INCIDENCIA_ASIGNADA), "asignado_a_id": None}, FOLIO_INCIDENCIA)

    assert _asignado(acc, mocks["guardar"].call_args.args[0]["answers"]) is None


@pytest.mark.bug(1774)
def test_usuario_que_no_esta_en_el_catalogo_no_se_guarda(accesos_no_api, mocker):
    acc = accesos_no_api
    _catalogo(acc, mocker)
    mocks = editar_simulado(acc, mocker, antes=INCIDENCIA_CON_FALLA)

    acc.update_incidence({**_edicion(INCIDENCIA_CON_FALLA), "asignado_a_id": OTRO_USUARIO_ID}, FOLIO_INCIDENCIA)

    assert _asignado(acc, mocks["guardar"].call_args.args[0]["answers"]) is None


@pytest.mark.bug(1774)
def test_sin_permiso_no_reasigna(accesos_no_api, mocker):
    """Reasignar es un dato: quien no la creó ni es admin recibe 403."""
    acc = accesos_no_api
    _catalogo(acc, mocker)
    mocks = editar_simulado(acc, mocker, antes=INCIDENCIA_AJENA_ASIGNADA)

    res = acc.update_incidence({**_edicion(INCIDENCIA_AJENA_ASIGNADA), "asignado_a_id": OTRO_USUARIO_ID},
                               FOLIO_INCIDENCIA)

    assert res.get("status_code") == 403
    assert not mocks["guardar"].called


@pytest.mark.bug(1774)
def test_agregar_seguimiento_conserva_el_asignado(accesos_no_api, mocker):
    acc = accesos_no_api
    _catalogo(acc, mocker)
    guardar = seguimiento_simulado(acc, mocker, [dict(INCIDENCIA_ASIGNADA)])

    acc.update_incidence_seguimiento(FOLIO_INCIDENCIA, {"accion_correctiva_incidencia": "Se revisó",
                                                        "fecha_inicio_seg": "2026-12-08 10:00:00"}, None)

    asignado = _asignado(acc, guardar.call_args.args[0]["answers"])
    assert asignado[acc.mf["id_usuario"]] == [USUARIO_ASIGNADO["id"]]


@pytest.mark.bug(1774)
def test_catalogo_de_usuarios_ordenado_por_nombre(accesos_no_api, mocker):
    acc = accesos_no_api
    mf = acc.mf
    mocker.patch.object(acc.lkf_api, "search_catalog", return_value=[
        {mf["nombre_usuario"]: "Zeta", mf["id_usuario"]: 2},
        {mf["nombre_usuario"]: "alfa", mf["id_usuario"]: [1]},
        {mf["nombre_usuario"]: "Sin id"},
    ])

    assert acc.catalogo_usuarios_incidencias() == [{"id": 1, "nombre": "alfa"}, {"id": 2, "nombre": "Zeta"}]
