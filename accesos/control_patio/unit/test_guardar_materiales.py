# coding: utf-8

"""
Guardar los materiales del camión desde el detalle (save_bitac_transportista_record
con materiales) sin tocar la cuenta: se simulan el camión de antes y el guardado,
y se revisa qué escribe el back en cada fila de materiales.
Notion: TB-434.
"""

import pytest

from ..data.control_patio_data import REGISTRO_CAMION, MATERIALES_INSPECCIONADOS, GUARDADO_PATIO_OK

pytestmark = pytest.mark.back("sanic")


@pytest.mark.unit
@pytest.mark.bug(1933)
@pytest.mark.target("save_bitac_transportista_record")
def test_guardar_materiales_sin_la_inspeccion_conserva_la_inspeccion_guardada(accesos_no_api, mocker):
    """
    TB-434: guardar unidades manda los materiales con producto, lote,
    cantidad esperada, peso, volumen y referencia; la inspección (cantidades,
    evidencia y comentario) no viene. El back reescribe la fila completa: si
    pone vacío lo que no llega, se borra la inspección del material.
    Ticket 2612-1933 (sale de 2612-1781, que se corrigió solo en el front).
    Bug 2612-1933 corregido (Sanic 0d14b72, addons 55514153).
    """
    acc = accesos_no_api
    f = acc.bitacora_transportista_fields
    guardado = MATERIALES_INSPECCIONADOS[1]
    mocker.patch.object(acc, "get_bitac_transportista_record", return_value={"materiales": [dict(m) for m in MATERIALES_INSPECCIONADOS]})
    patch = mocker.patch.object(acc.lkf_api, "patch_multi_record", return_value=GUARDADO_PATIO_OK)

    acc.save_bitac_transportista_record(REGISTRO_CAMION, {"materiales": [{
        "index": 1,
        "producto": guardado["producto"],
        "lote": guardado["lote"],
        "cant_esperada": guardado["cantidad"],
        "ref": guardado["no_referencia"],
    }]})

    fila = patch.call_args.kwargs["answers"][f["grupo_materiales"]][1]
    inspeccion = {
        "cantidad_fisica_material": guardado["cantidad_fisica"],
        "cantidad_buena_material": guardado["cantidad_buena"],
        "cantidad_danada_material": guardado["cantidad_danada"],
        "cantidad_faltante_material": guardado["cantidad_faltante"],
        "evidencia_material": guardado["evidencia"],
        "comentario_material": guardado["comentario"],
    }
    # Vale no mandar la clave (el patch no la toca) o mandarla con lo guardado; vacía, no.
    pisadas = {k: fila[f[k]] for k, valor in inspeccion.items() if f[k] in fila and fila[f[k]] != valor}
    assert not pisadas, f"El back vació la inspección que no llegó: {pisadas}"
