# coding: utf-8
import pytest


@pytest.fixture(autouse=True)
def sin_cola_real(request, monkeypatch):
    """La cola de sincronización vive en el Mongo de la cuenta activa: sin esto, una prueba
    que corre un paso en segundo plano deja ahí un renglón que producción intenta mandar.
    La prueba que la necesita pone la suya en `acc._sync_cola`."""
    if request.node.get_closest_marker("back") is None or "sanic" not in request.node.get_closest_marker("back").args:
        return
    from lkf_addons.accesos.contratistas_sync_cola import ColaSyncMixin

    def _cola(self):
        if "_sync_cola" not in self.__dict__:
            raise RuntimeError("Las pruebas no usan la cola real de la cuenta.")
        return self.__dict__["_sync_cola"]

    monkeypatch.setattr(ColaSyncMixin, "_cola", _cola)
