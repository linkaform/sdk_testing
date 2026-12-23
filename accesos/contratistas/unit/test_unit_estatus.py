# coding: utf-8

"""Contratistas: los demás casos de TB-404 a TB-407 (estado de la fila, estatus
de contrato y de documento, subcontratación). El caso principal de cada uno
está en test_unit_cases.py (máximo 10, es lo que corre ./lkf test).

Se corren a mano.
"""

import pytest

from ..data.contratistas_data import CLIENTE, OTRO_CLIENTE
from .test_unit_cases import (
    estado_de_la_fila,
    estatus_del_contrato,
    estatus_del_documento,
    mensaje,
    validar_subcontratacion,
)

pytestmark = pytest.mark.back("sanic")


@pytest.mark.unit
@pytest.mark.target("_cum_estado")
def test_la_fila_sale_vencida_si_lo_aprobado_ya_vencio(accesos_no_api, mocker):
    """TB-404: aprobado con vigencia hasta ayer."""
    assert estado_de_la_fila(accesos_no_api, mocker, "aprobado", "2026-06-14") == "Vencido"


@pytest.mark.unit
@pytest.mark.target("_cum_estado")
def test_la_fila_sale_cumplida_si_lo_aprobado_sigue_vigente(accesos_no_api, mocker):
    """TB-404: aprobado y vigente."""
    assert estado_de_la_fila(accesos_no_api, mocker, "aprobado", "2026-12-31") == "Cumplido"


@pytest.mark.unit
@pytest.mark.target("_cum_estado")
def test_la_fila_sale_por_revisar_si_ese_cliente_no_ha_decidido(accesos_no_api, mocker):
    """TB-404: que otro cliente ya haya aprobado no cuenta."""
    assert estado_de_la_fila(accesos_no_api, mocker, "pendiente") == "Por revisar"


@pytest.mark.unit
@pytest.mark.target("ctr_calcular_estatus")
def test_un_contrato_pausado_a_mano_gana_a_todo(accesos_no_api, mocker):
    """TB-405: aunque ya venció y le faltan documentos."""
    estatus = estatus_del_contrato(accesos_no_api, mocker, "2026-01-01", manual="pausado", limitantes_pendientes=True)
    assert estatus == "Pausado"


@pytest.mark.unit
@pytest.mark.target("ctr_calcular_estatus")
def test_un_contrato_cancelado_a_mano_sale_cancelado_sin_fecha_de_fin(accesos_no_api, mocker):
    """TB-405: el estatus manual no necesita fecha de fin."""
    assert estatus_del_contrato(accesos_no_api, mocker, None, manual="cancelado") == "Cancelado"


@pytest.mark.unit
@pytest.mark.target("ctr_calcular_estatus")
def test_un_contrato_que_termino_ayer_sale_vencido(accesos_no_api, mocker):
    """TB-405: hoy es 2026-06-15."""
    assert estatus_del_contrato(accesos_no_api, mocker, "2026-06-14") == "Vencido"


@pytest.mark.unit
@pytest.mark.target("ctr_calcular_estatus")
def test_un_contrato_al_que_le_quedan_30_dias_sale_por_vencer(accesos_no_api, mocker):
    """TB-405: 30 días es el límite y todavía cuenta."""
    assert estatus_del_contrato(accesos_no_api, mocker, "2026-07-15") == "Por vencer"


@pytest.mark.unit
@pytest.mark.target("ctr_calcular_estatus")
def test_un_contrato_al_que_le_quedan_31_dias_sale_activo(accesos_no_api, mocker):
    """TB-405: un día después del límite."""
    assert estatus_del_contrato(accesos_no_api, mocker, "2026-07-16") == "Activo"


@pytest.mark.unit
@pytest.mark.target("_doc_estatus")
def test_un_documento_sale_rechazado_si_un_solo_cliente_lo_rechazo(accesos_no_api, mocker):
    """TB-406: basta un rechazo."""
    assert estatus_del_documento(accesos_no_api, mocker, ["aprobado", "rechazado", "aprobado"]) == "Rechazado"


@pytest.mark.unit
@pytest.mark.target("_doc_estatus")
def test_un_documento_vigente_que_todos_aprobaron_sale_aceptado(accesos_no_api, mocker):
    """TB-406: todos aprobaron."""
    assert estatus_del_documento(accesos_no_api, mocker, ["aprobado", "aprobado"], "2026-12-31") == "Aceptado"


@pytest.mark.unit
@pytest.mark.target("_doc_estatus")
def test_un_documento_que_todos_aprobaron_pero_ya_vencio_sale_vencido(accesos_no_api, mocker):
    """TB-406: Vencido gana a Aceptado."""
    assert estatus_del_documento(accesos_no_api, mocker, ["aprobado", "aprobado"], "2026-06-14") == "Vencido"


@pytest.mark.unit
@pytest.mark.target("_doc_estatus")
def test_un_documento_sin_aprobaciones_sale_por_revisar(accesos_no_api, mocker):
    """TB-406: nadie ha decidido."""
    assert estatus_del_documento(accesos_no_api, mocker, []) == "Por revisar"


@pytest.mark.unit
@pytest.mark.target("_rel_validar_subcontratacion", "_rel_cadena")
def test_una_subcontratacion_valida_regresa_el_nivel_de_la_hija(accesos_no_api, mocker):
    """TB-407: el padre es nivel 1, la hija queda en 2."""
    assert validar_subcontratacion(accesos_no_api, mocker) == 2


@pytest.mark.unit
@pytest.mark.target("_rel_validar_subcontratacion", "_rel_cadena")
def test_no_se_subcontrata_con_la_relacion_padre_inactiva(accesos_no_api, mocker):
    """TB-407: la relación padre tiene que estar activa."""
    with pytest.raises(Exception) as exc:
        validar_subcontratacion(accesos_no_api, mocker, estatus="inactivo")
    assert "padre est" in mensaje(exc)


@pytest.mark.unit
@pytest.mark.target("_rel_validar_subcontratacion", "_rel_cadena")
def test_no_se_subcontrata_a_nombre_de_quien_no_es_el_contratista_del_padre(accesos_no_api, mocker):
    """TB-407: el cliente de la hija debe ser el contratista del padre."""
    with pytest.raises(Exception) as exc:
        validar_subcontratacion(accesos_no_api, mocker, cliente=OTRO_CLIENTE)
    assert "debe ser el contratista" in mensaje(exc)


@pytest.mark.unit
@pytest.mark.target("_rel_validar_subcontratacion", "_rel_cadena")
def test_no_se_subcontrata_mas_alla_del_nivel_3(accesos_no_api, mocker):
    """TB-407: con el padre en nivel 3 la hija sería nivel 4."""
    with pytest.raises(Exception) as exc:
        validar_subcontratacion(accesos_no_api, mocker, nivel=3)
    assert "nivel m" in mensaje(exc)


@pytest.mark.unit
@pytest.mark.target("_rel_validar_subcontratacion", "_rel_cadena")
def test_no_se_subcontrata_a_quien_ya_esta_en_la_cadena(accesos_no_api, mocker):
    """TB-407: el cliente de arriba no puede ser subcontratista de su contratista (ciclo)."""
    with pytest.raises(Exception) as exc:
        validar_subcontratacion(accesos_no_api, mocker, contratista=CLIENTE)
    assert "ciclo" in mensaje(exc)
