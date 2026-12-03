# coding: utf-8

"""
Datos de prueba para la sección Logs (Script Log y Workflow Log; scripts
script_logs_sdk.py y workflow_logs_sdk.py de Sanic).
"""

from datetime import datetime

# Nombres que resuelve _name_maps con la API: scripts que el usuario puede ver
# y usuarios de la cuenta.
SCRIPTS_VISIBLES = {101: "Cierre de turno", 102: "Alta de usuario", 103: "Cierre masivo de pases"}
USUARIOS_CUENTA = {10: "Seguridad QA"}

# Filtro de fechas del Script Log (YYYY-MM-DD) y el rango que debe consultar:
# del inicio del primer día al último milisegundo del día final.
FECHA_INICIO = "2026-11-01"
FECHA_FIN = "2026-11-02"
DESDE = datetime(2026, 11, 1)
HASTA = datetime(2026, 11, 2, 23, 59, 59, 999000)

# Buscar por nombre de script (sin mayúsculas): "cierre" está en dos de los
# tres scripts visibles.
NOMBRE_SCRIPT = "CIERRE"
IDS_CON_ESE_NOMBRE = {101, 103}

# Logs guardados en script_log (lo mínimo que lee list_script_logs).
LOGS_GUARDADOS = [
    {"_id": "6a0000000000000000000371", "script_id": 101, "user_id": 10, "status": "done", "traceback": ""},
    {"_id": "6a0000000000000000000372", "script_id": 102, "user_id": 10, "status": "done", "traceback": ""},
    {"_id": "6a0000000000000000000373", "script_id": 103, "user_id": 10, "status": "done", "traceback": ""},
]
# Página de 2 logs cuando hay 3: hay página siguiente.
LOGS_POR_PAGINA = 2

# traceback de script_log: con archivo trae la URL del log en Backblaze; sin
# archivo trae el texto del error.
URL_LOG = "https://f001.backblazeb2.com/file/app-linkaform/logs/qa_script_374.log"
TEXTO_ERROR = "Traceback (most recent call last): KeyError 'folio'"
LOGS_CON_Y_SIN_ARCHIVO = [
    {"_id": "6a0000000000000000000374", "script_id": 101, "user_id": 10, "status": "done", "traceback": URL_LOG},
    {"_id": "6a0000000000000000000375", "script_id": 102, "user_id": 10, "status": "done", "traceback": TEXTO_ERROR},
]
# URLs que no se deben descargar: otro host y Backblaze sin https.
URL_OTRO_HOST = "https://otro-sitio.com/logs/qa_script_375.log"
URL_SIN_HTTPS = "http://f001.backblazeb2.com/file/app-linkaform/logs/qa_script_375.log"

# Contenido de un archivo de log: el comando completo guarda el token del
# usuario como Bearer y el jwt suelto. El jwt es falso: solo tiene la forma
# que oculta Sanic (eyJ + tres partes), no se puede decodificar.
TOKEN_BEARER = "Bearer qa376.token-del-usuario"
JWT_USUARIO = "eyJfalso_QA376.no_es_un_token.firma_qa"
CONTENIDO_LOG = f"Authorization: {TOKEN_BEARER}\njwt={JWT_USUARIO}\nfin del script\n"

# Ejecuciones de workflow (lo que lee list_workflow_logs): un "Ejecutar
# script" (regla 7) con el log en Backblaze, un "Enviar correo" (regla 5) cuya
# respuesta también es una URL, y un "Ejecutar script" que falló sin archivo.
ERROR_WORKFLOW = "Script terminó con error: KeyError 'folio'"
EJECUCIONES_WORKFLOW = [
    {"_id": "6a0000000000000000000378", "workflow_rule": 7, "workflow_sucess": True, "response_head": URL_LOG},
    {"_id": "6a0000000000000000000379", "workflow_rule": 5, "workflow_sucess": True, "response_head": URL_LOG},
    {"_id": "6a0000000000000000000380", "workflow_rule": 7, "workflow_sucess": False, "response_head": ERROR_WORKFLOW},
]
# Id que llega al detalle cuando no es un ObjectId.
ID_INVALIDO = "no-es-un-id"

# Detalle de una ejecución (get_workflow_log_detail): la petición del registro
# es JSON con el token en los headers; la respuesta del workflow es texto con
# el jwt suelto.
ID_EJECUCION = "6a0000000000000000000380"
FOLIO_REGISTRO = "1-380"
DETALLE_EJECUCION = {
    "_id": ID_EJECUCION,
    "record_request_content": '{"headers": {"Authorization": "' + TOKEN_BEARER + '"}, "folio": "' + FOLIO_REGISTRO + '"}',
    "workflow_response_content": f"respuesta del script con jwt {JWT_USUARIO}",
    "record_response_code": 201,
}
