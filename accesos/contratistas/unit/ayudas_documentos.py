# coding: utf-8

"""Datos y funciones que comparten los tests de documentos de contratistas.

Sus fixtures (`cliente_con_umbral` y `cuenta_sync`) están en conftest.py.
"""

import simplejson

from ..data.contratistas_data import CLIENTE, CONTRATISTA, OTRO_CLIENTE

REL, DOC = "6900000000000000000000e1", "6900000000000000000000d9"
REQ = "6900000000000000000000r1"
BUENA = {"legible": True, "confianza": 88, "alertas": [],
         "mapeo": {"id": REQ, "confianza": 90}, "propietario": {"id": "emp1", "confianza": 90},
         "campos": {"vigencia_fin": "2027-01-31"}}


def opt(valor):
    """lkf_addons de Sanic no existe en el contenedor de addons: se importa al usarlo."""
    from lkf_addons.accesos.contratistas_contratos import opt as _opt
    return _opt(valor)


def _doc_pendiente(acc, decision="Pendiente"):
    f = acc.ctr_f["documentos_de_cumplimiento"]
    return f, {"_id": "d1", "answers": {
        f["requerimiento_id"]: REQ, f["dueno_empresa_id"]: "ctr1", f["dueno_empleado_id"]: "emp1",
        f["archivo"]: [{"file_name": "imss.pdf", "file_url": "https://x/imss.pdf"}],
        f["vigencia_fin"]: BUENA["campos"]["vigencia_fin"],
        # La lectura del contratista dice 99: no debe contar.
        f["lectura_ia"]: simplejson.dumps({**BUENA, "confianza": 99}),
        f["aprobaciones"]: [{f["aprobacion_cliente_id"]: "cli1", f["aprobacion_cliente"]: "Cliente Uno",
                             f["aprobacion_decision"]: opt(decision)}],
        f["versiones"]: [{f["version_numero"]: 1, f["version_estatus"]: opt("Por revisar")}],
    }}


def documento_sync(c, decision="Aprobado", versiones=1, **otros):
    f = c.f
    return {
        f["dueno_tipo"]: opt("Empresa"), f["dueno_empresa_id"]: CONTRATISTA,
        f["compartido_con"]: [{f["compartido_con_id"]: CLIENTE, f["compartido_con_nombre"]: "Cliente"},
                              {f["compartido_con_id"]: OTRO_CLIENTE, f["compartido_con_nombre"]: "Otro"}],
        f["aprobaciones"]: [{f["aprobacion_cliente_id"]: CLIENTE, f["aprobacion_decision"]: opt(decision)}],
        f["versiones"]: versiones if isinstance(versiones, list) else [{f["version_numero"]: i + 1} for i in range(versiones)],
        **{f[k]: v for k, v in otros.items()}}


def con_requerimiento(acc, mocker, vigencia=(30, "días")):
    """El requerimiento REQ de la cuenta, con esa vigencia (None = permanente)."""
    f, leer = acc.ctr_f["requerimientos_de_cumplimiento"], acc._ctr_get
    n, unidad = vigencia or (None, "días")
    req = {"_id": REQ, "answers": {f["nombre"]: "Constancia", f["vigencia_n"]: n, f["vigencia_unidad"]: opt(unidad)}}
    mocker.patch.object(acc, "REQUERIMIENTOS_FORM", 77, create=True)
    mocker.patch.object(acc, "_ctr_get", side_effect=lambda form, i: (req if i == REQ else None) if form == 77 else leer(form, i))


def lectura(emision="2026-06-10", **mas):
    """Lo que leyó la IA de un archivo que solo trae su emisión."""
    return {**BUENA, "campos": {"vigencia_inicio": emision}, **mas}


def recibir(c, answers):
    return c.acc._sync_in_documento(c.acc, REL, {"documento_id": DOC, "answers": answers})
