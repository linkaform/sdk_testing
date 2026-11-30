# coding: utf-8

"""Logs: Script Log (list_script_logs y get_script_log_content) y Workflow Log
(list_workflow_logs y get_workflow_log_detail), sin tocar la cuenta.
Notion: TB-371 a TB-380 (TB-372 en test_list_script_logs.py).

Unitarios principales de la seccion (maximo 10) y sus C10_TRIGGERS:
./lkf test corre este archivo cuando cambia alguna funcion de C10_TRIGGERS.
La seccion solo existe en Sanic: los tests llevan back("sanic") y en addons
salen SKIPPED.
"""

import pytest

from .helpers import script_logs_simulados, workflow_logs_simulados
from ..data.logs_data import (
    FECHA_INICIO,
    FECHA_FIN,
    DESDE,
    HASTA,
    LOGS_GUARDADOS,
    LOGS_POR_PAGINA,
    URL_LOG,
    LOGS_CON_Y_SIN_ARCHIVO,
    URL_OTRO_HOST,
    URL_SIN_HTTPS,
    TOKEN_BEARER,
    JWT_USUARIO,
    CONTENIDO_LOG,
    ERROR_WORKFLOW,
    EJECUCIONES_WORKFLOW,
    ID_INVALIDO,
    ID_EJECUCION,
    FOLIO_REGISTRO,
    DETALLE_EJECUCION,
)

pytestmark = pytest.mark.back("sanic")

C10_TRIGGERS = ["_to_date", "_build_match", "get_script_log_content", "get_workflow_log_detail", "list_script_logs", "list_workflow_logs"]


@pytest.mark.unit
@pytest.mark.target("list_script_logs", "_to_date")
def test_script_log_el_filtro_de_fechas_toma_el_dia_completo(script_logs, mocker):
    """
    TB-371: el filtro de fechas del Script Log manda solo el día
    (YYYY-MM-DD). list_script_logs debe consultar desde el inicio del primer
    día hasta el último milisegundo del día final; si cortara a las 00:00 del
    día final, los logs de ese día no saldrían.
    """
    logs = script_logs
    coleccion = script_logs_simulados(logs, mocker)

    logs.list_script_logs(date1=FECHA_INICIO, date2=FECHA_FIN)

    match = coleccion.find.call_args.args[0]
    assert match["start_date"] == {"$gte": DESDE, "$lte": HASTA}


@pytest.mark.unit
@pytest.mark.target("list_script_logs")
def test_script_log_la_lista_sabe_si_hay_pagina_siguiente_sin_contar_todos_los_logs(script_logs, mocker):
    """
    TB-373: la colección de logs tiene millones de registros, así que la
    lista no los cuenta: pide una fila de más y con ella sabe si hay página
    siguiente. Esa fila extra no se muestra.
    """
    logs = script_logs
    coleccion = script_logs_simulados(logs, mocker, registros=LOGS_GUARDADOS)

    res = logs.list_script_logs(limit=LOGS_POR_PAGINA)

    coleccion.find.return_value.sort.return_value.skip.return_value.limit.assert_called_once_with(LOGS_POR_PAGINA + 1)
    coleccion.count_documents.assert_not_called()
    assert res["has_next"] is True
    assert res["records_on_page"] == LOGS_POR_PAGINA
    assert [r["id"] for r in res["records"]] == [r["_id"] for r in LOGS_GUARDADOS[:LOGS_POR_PAGINA]]


@pytest.mark.unit
@pytest.mark.target("list_script_logs")
def test_script_log_solo_los_logs_con_archivo_traen_liga(script_logs, mocker):
    """
    TB-374: el botón para ver el log solo debe aparecer cuando el log tiene
    archivo (el traceback es la URL). Si el traceback es el texto de un
    error, no hay archivo que abrir y no debe traer liga.
    """
    logs = script_logs
    script_logs_simulados(logs, mocker, registros=LOGS_CON_Y_SIN_ARCHIVO)

    con_archivo, sin_archivo = logs.list_script_logs()["records"]

    assert (con_archivo["has_log"], con_archivo["log_url"]) == (True, URL_LOG)
    assert (sin_archivo["has_log"], sin_archivo["log_url"]) == (False, "")


@pytest.mark.unit
@pytest.mark.target("get_script_log_content")
def test_script_log_no_se_descarga_un_log_de_una_url_que_no_es_de_backblaze(script_logs, mocker):
    """
    TB-375: el contenido del log lo descarga el servidor, así que
    get_script_log_content solo debe aceptar URLs https de Backblaze. Con otro
    host o sin https responde "URL de log no valida" sin descargar nada; si
    no, cualquiera podría usar la ruta para que el servidor pida otras URLs.
    """
    logs = script_logs
    descargar = mocker.patch("requests.get")

    assert logs.get_script_log_content(URL_OTRO_HOST) == {"error": "URL de log no valida"}
    assert logs.get_script_log_content(URL_SIN_HTTPS) == {"error": "URL de log no valida"}

    descargar.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("get_script_log_content")
def test_script_log_el_contenido_del_log_oculta_el_token_del_usuario(script_logs, mocker):
    """
    TB-376: el archivo de log guarda el comando completo del script, con el
    token del usuario. get_script_log_content lo muestra y permite
    descargarlo, así que debe ocultar el Bearer y el jwt antes de regresarlo.
    """
    logs = script_logs
    respuesta = mocker.MagicMock(status_code=200, content=CONTENIDO_LOG.encode())
    mocker.patch("requests.get", return_value=respuesta)

    contenido = logs.get_script_log_content(URL_LOG)["content"]

    assert TOKEN_BEARER not in contenido and JWT_USUARIO not in contenido, "El log muestra el token del usuario"
    assert "Bearer ***" in contenido and "***jwt***" in contenido


@pytest.mark.unit
@pytest.mark.target("list_workflow_logs", "_build_match")
def test_workflow_log_el_filtro_de_exito_o_error_usa_el_resultado_de_la_ejecucion(workflow_logs, mocker):
    """
    TB-377: el filtro de estatus del Workflow Log manda "success" o "error".
    list_workflow_logs debe filtrar por el resultado de la ejecución
    (workflow_sucess en verdadero o falso); si no, la pestaña de errores
    mezcla ejecuciones que salieron bien.
    """
    logs = workflow_logs
    coleccion = workflow_logs_simulados(logs, mocker)

    logs.list_workflow_logs(status="success")
    logs.list_workflow_logs(status="error")

    exito, error = [llamada.args[0][0]["$match"] for llamada in coleccion.aggregate.call_args_list]
    assert exito.get("workflow_sucess") is True
    assert error.get("workflow_sucess") is False


@pytest.mark.unit
@pytest.mark.target("list_workflow_logs")
def test_workflow_log_solo_ejecutar_script_trae_liga_y_los_errores_traen_su_mensaje(workflow_logs, mocker):
    """
    TB-378: en el Workflow Log solo la acción "Ejecutar script" tiene archivo
    de log; otra acción cuya respuesta sea una URL no debe mostrar liga. Una
    ejecución que falló sin archivo debe traer el mensaje de error para que
    se vea qué pasó.
    """
    logs = workflow_logs
    workflow_logs_simulados(logs, mocker, registros=EJECUCIONES_WORKFLOW)

    script, correo, fallido = logs.list_workflow_logs()["records"]

    assert (script["has_log"], script["log_url"]) == (True, URL_LOG)
    assert (correo["has_log"], correo["log_url"]) == (False, "")
    assert (fallido["has_log"], fallido["error"]) == (False, ERROR_WORKFLOW)


@pytest.mark.unit
@pytest.mark.target("get_workflow_log_detail")
def test_workflow_log_el_detalle_con_un_id_invalido_da_error_sin_consultar(workflow_logs, mocker):
    """
    TB-379: si el detalle de una ejecución se pide con un id que no es
    ObjectId, get_workflow_log_detail debe responder "id invalido" sin
    consultar la colección, en lugar de tronar con el error de bson.
    """
    logs = workflow_logs
    coleccion = workflow_logs_simulados(logs, mocker)

    assert logs.get_workflow_log_detail(ID_INVALIDO) == {"error": "id invalido"}

    coleccion.aggregate.assert_not_called()


@pytest.mark.unit
@pytest.mark.target("get_workflow_log_detail")
def test_workflow_log_el_detalle_oculta_secretos_y_muestra_el_json(workflow_logs, mocker):
    """
    TB-380: el detalle de una ejecución muestra las peticiones y respuestas
    guardadas, que traen el token del usuario. get_workflow_log_detail debe
    ocultar el Bearer y el jwt, y regresar como objeto lo que es JSON para que
    el front lo muestre ordenado.
    """
    logs = workflow_logs
    workflow_logs_simulados(logs, mocker, registros=[DETALLE_EJECUCION])

    detalle = logs.get_workflow_log_detail(ID_EJECUCION)

    peticion = detalle["record_request"]
    assert isinstance(peticion, dict), f"La petición no se regresó como JSON: {peticion!r}"
    assert peticion["headers"]["Authorization"] == "Bearer ***"
    assert peticion["folio"] == FOLIO_REGISTRO
    respuesta = detalle["workflow_response"]
    assert JWT_USUARIO not in respuesta and "***jwt***" in respuesta, "La respuesta muestra el jwt del usuario"
