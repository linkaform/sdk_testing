# coding: utf-8

"""Contratistas: avisar a los empleados lo que les falta (MX-04).

La campana decía "Alerta enviada" sin mandar nada. Back:
contratistas_avisos_empleados.py. Se corren a mano (no están en
test_unit_cases.py).
"""

import pytest

pytestmark = pytest.mark.back("sanic")

ANA, BETO = "6900000000000000000000e1", "6900000000000000000000e2"


@pytest.fixture
def empresa(accesos_no_api, mocker):
    """Mi empresa con dos empleados; nada sale de verdad: correos y bandeja se guardan aquí."""
    acc = accesos_no_api
    acc.CUMPLIMIENTO_FORM = acc.SESIONES_FORM = 1
    acc.correos, acc.bandeja, acc.filas = [], [], []
    acc.gente = {ANA: {"nombre": "Ana", "estatus": "Activo", "usuario": {"id": 7, "email": "ana@prueba.mx"}},
                 BETO: {"nombre": "Beto", "estatus": "Activo", "usuario": None}}
    mocker.patch.object(acc, "_emp_editable", side_effect=lambda i: {"_id": i, "answers": {}})
    mocker.patch.object(acc, "emp_out", side_effect=lambda r: acc.gente[r["_id"]])
    mocker.patch.object(acc, "ctr_empresa_activa_id", return_value="emp")
    mocker.patch.object(acc, "_ctr_empresa_ref", return_value={"razon_social": "Limpieza PRUEBA"})
    mocker.patch.object(acc, "_ctr_find", side_effect=lambda *a, **k: acc.filas)
    mocker.patch.object(acc, "cum_filas_que_cuentan", side_effect=lambda f: f)
    mocker.patch.object(acc, "_ntf_enviar_correo", side_effect=lambda d, t, m: acc.correos.append((d["email"], m)) or True)
    db = mocker.Mock(save=lambda d: acc.bandeja.append(d))
    mocker.patch.object(acc, "get_couch_user_db", return_value=db)
    return acc


def fila(acc, empleado, requerimiento, estado):
    f = acc.ctr_f["cumplimiento_de_requerimientos"]
    return {"_id": requerimiento, "answers": {
        f["sujeto_empleado_id"]: empleado, f["requerimiento_id"]: requerimiento,
        f["requerimiento"]: requerimiento, f["estado"]: estado}}


@pytest.mark.unit
@pytest.mark.target("notificar_empleados")
def test_el_aviso_llega_por_correo_y_bandeja_con_lo_que_falta(empresa):
    """Solo lo pendiente: lo aceptado no se menciona."""
    empresa.filas = [fila(empresa, ANA, "INE", "vencido"), fila(empresa, ANA, "RFC", "cumplido")]

    r = empresa.notificar_empleados([ANA])

    assert [x["id"] for x in r["enviados"]] == [ANA]
    destino, mensaje = empresa.correos[0]
    assert destino == "ana@prueba.mx"
    assert "INE" in mensaje and "RFC" not in mensaje
    assert empresa.bandeja[0]["record"]["total"] == 1


@pytest.mark.unit
@pytest.mark.target("notificar_empleados")
def test_quien_no_tiene_correo_ni_usuario_se_reporta(empresa):
    """Antes la pantalla decía "enviada" siempre."""
    empresa.filas = [fila(empresa, BETO, "INE", "por_subir")]

    r = empresa.notificar_empleados([BETO])

    assert r["enviados"] == []
    assert [x["id"] for x in r["sin_aviso"]] == [BETO]


@pytest.mark.unit
@pytest.mark.target("notificar_empleados")
def test_a_quien_no_le_falta_nada_no_se_le_avisa(empresa):
    empresa.filas = [fila(empresa, ANA, "INE", "cumplido")]

    r = empresa.notificar_empleados([ANA])

    assert [x["id"] for x in r["omitidos"]] == [ANA]
    assert empresa.correos == [] and empresa.bandeja == []


@pytest.mark.unit
@pytest.mark.target("notificar_empleados")
def test_si_el_correo_falla_queda_la_bandeja(empresa, mocker):
    empresa.filas = [fila(empresa, ANA, "INE", "rechazado")]
    mocker.patch.object(empresa, "_ntf_enviar_correo", side_effect=Exception("sin servicio"))

    enviado = empresa.notificar_empleados([ANA])["enviados"][0]

    assert enviado["portal"] and not enviado["correo_enviado"]


@pytest.mark.unit
@pytest.mark.target("notificar_empleados")
def test_se_avisa_de_las_sesiones_donde_falto(empresa, mocker):
    """Cuenta la falta marcada y la sesión finalizada sin asistencia; no la que asistió."""
    def sesion(nombre, estatus, asistencia):
        return {"nombre": nombre, "estatus": estatus, "fecha_inicio": "2026-12-01",
                "participantes": [{"empleado": {"id": ANA}, "asistencia": asistencia}]}
    empresa.filas = [sesion("Alturas", "En curso", {"2026-12-01": "Faltó"}),
                     sesion("Fuego", "Finalizada", {}),
                     sesion("Izaje", "Finalizada", {"2026-12-01": "Asistió"})]
    mocker.patch.object(empresa, "ses_out", side_effect=lambda r: r)

    r = empresa.notificar_empleados([ANA], "sesiones")

    assert r["enviados"][0]["pendientes"] == 2
    assert "Izaje" not in empresa.correos[0][1]
