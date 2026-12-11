"""
Fixtures de las pruebas del módulo Operaciones (Tareas).

La pantalla Operaciones > Tareas la sirve Sanic (tareas_sdk.py -> la clase Tareas de
lkf_addons.operaciones.app, en lkf-sanic-apps) y su clase no existe en addons. Igual que en
Base, aquí no se usa lkf_back.activar(): con --back=sanic (o LKF_BACK=sanic) se importa la
clase de Sanic directo y en addons los tests salen SKIPPED por su marker back("sanic"). En
addons no se carga nada: account_settings y la clase solo se importan con Sanic.
"""

import copy
import os
import sys

import pytest

# marker target + --target= para ./lkf test (ver ../lkf_target.py)
# marker back("sanic") (ver ../lkf_back.py)
import lkf_back
pytest_plugins = ["lkf_target", "lkf_back"]
if lkf_back.back() == "sanic":
    for ruta in (lkf_back.SANIC_APP, os.path.join(lkf_back.SANIC_APP, "config")):
        if ruta not in sys.path:
            sys.path.insert(0, ruta)
    from lkf_addons.operaciones.app import Tareas
    from account_settings import settings

from .tareas.data.tareas_data import IDS_CUENTA, USUARIO_SESION


@pytest.fixture(scope="session")
def _tareas_base():
    """La instancia se crea una sola vez por corrida, como en la ruta de Sanic."""
    return Tareas(settings)


@pytest.fixture
def tareas(_tareas_base, mocker):
    """Copia de la instancia de la corrida, sin red ni Mongo: los ids de la cuenta (que en
    producción salen de lkm.*) son fijos, `cr` y `lkf_api` son mocks y quien llama es el
    usuario de la cuenta. Cada test arma lo que necesita con mocker."""
    svc = copy.copy(_tareas_base)
    svc.user = dict(USUARIO_SESION)
    for nombre, valor in IDS_CUENTA.items():
        mocker.patch.object(type(svc), nombre, new_callable=mocker.PropertyMock, return_value=valor)
    mocker.patch.object(svc, "cr", mocker.MagicMock(), create=True)
    mocker.patch.object(svc, "lkf_api", mocker.MagicMock())
    # Si se puede leer con la credencial de la cuenta en nombre de quien llama: por defecto sí, para
    # que leer empleados no consulte roles ni menús. Las pruebas de la credencial lo deciden con
    # `svc._may_use_account_jwt.return_value` y prueban el método real desde la clase.
    mocker.patch.object(svc, "_may_use_account_jwt", return_value=True)
    return svc
