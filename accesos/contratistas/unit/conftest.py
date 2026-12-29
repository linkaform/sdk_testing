# coding: utf-8
from types import SimpleNamespace

import pytest

from ..data.contratistas_data import CLIENTE, CONTRATISTA, HOY
from .ayudas_documentos import DOC, REL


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


@pytest.fixture
def cliente_con_umbral(accesos_no_api, mocker):
    """La cuenta de un cliente que decide con IA desde 80 %."""
    acc = accesos_no_api
    mocker.patch.object(acc, "_ctr_hoy", return_value=HOY)
    mocker.patch.object(acc, "get_umbral_ia", return_value={"umbral": 80})
    mocker.patch.object(acc, "ctr_empresa_propia", return_value={"_id": "cli1", "answers": {}})
    mocker.patch.object(acc, "ai", object(), create=True)
    mocker.patch.object(acc, "_doc_estatus", return_value="Aceptado")
    mocker.patch.object(acc, "_doc_recalcular")
    return acc


@pytest.fixture
def cuenta_sync(accesos_no_api, mocker):
    """Una cuenta en memoria con su relación. `cuenta_sync.doc` es el documento que ya
    tiene (None = no lo tiene) y `cuenta_sync.guardado` lo que se guardó."""
    acc = accesos_no_api
    fr = acc.ctr_f["relaciones_entre_empresas"]
    mocker.patch.object(acc, "DOCUMENTOS_FORM", 1, create=True)
    mocker.patch.object(acc, "RELACIONES_FORM", 2, create=True)
    mocker.patch.object(acc, "CONTRATOS_FORM", 3, create=True)
    c = SimpleNamespace(acc=acc, f=acc.ctr_f["documentos_de_cumplimiento"], doc=None, guardado=None, en_contrato=True)
    rel = {"_id": REL, "answers": {fr["cliente_id"]: CLIENTE, fr["cliente"]: "Cliente",
                                   fr["contratista_id"]: CONTRATISTA, fr["contratista"]: "Contratista"}}
    mocker.patch.object(acc, "_ctr_get", side_effect=lambda form, _id: rel if form == 2 else
                        {"_id": DOC, "answers": c.doc} if form == 1 and c.doc is not None else None)
    mocker.patch.object(acc, "_ctr_find", side_effect=lambda form, *a, **k: {"_id": "x"} if c.en_contrato else None)
    mocker.patch.object(acc, "_sync_puede_escribir", side_effect=lambda *a: c.doc is not None)
    mocker.patch.object(acc, "ctr_empresa_propia", return_value={"_id": CONTRATISTA, "answers": {}})
    mocker.patch.object(acc, "get_umbral_ia", return_value={"umbral": None})
    mocker.patch.object(acc, "_doc_recalcular")
    acc.fondo = mocker.patch.object(acc, "_sync_en_fondo")  # sin esto se anota en la cola real de la cuenta

    def guardar(_form, _id, answers, *_):
        c.guardado = answers
        return "creado"

    mocker.patch.object(acc, "sync_yo_remoto", return_value=SimpleNamespace(upsert=guardar))
    mocker.patch.object(acc, "_ctr_patch", side_effect=guardar)
    return c
