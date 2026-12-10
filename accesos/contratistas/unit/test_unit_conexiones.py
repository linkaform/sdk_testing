# coding: utf-8

"""Contratistas: conexiones entre cuentas. Hallazgo 1 del ensayo de la demo
(2026-12-08): dos relaciones del mismo cliente con la misma cuenta de
contratista rompen el sync, así que el canje las rechaza.

Unitarios de la sección que no están en test_unit_cases.py (máximo 10):
se corren a mano.
"""

import pytest

from ..data.contratistas_data import CLIENTE, CONTRATISTA

pytestmark = pytest.mark.back("sanic")

CUENTA = "10"
REL_NUEVA = "6900000000000000000000e4"
REL_VIEJA = "6900000000000000000000e1"
OTRA_EMPRESA = "6900000000000000000000a2"  # la misma cuenta dada de alta otra vez
EMPRESAS, RELACIONES, CONEXIONES = 101, 102, 103


def preparar(acc, mocker, vieja_contratista, estado, cuenta_remota=CUENTA, cuenta_id_en=OTRA_EMPRESA):
    """126 con la relación nueva (cliente -> CONTRATISTA) y una vieja del mismo
    cliente con `vieja_contratista`, conectada en `estado` con `cuenta_remota`."""
    from lkf_addons.accesos.contratistas_contratos import opt

    fx, fr, fe = (acc.ctr_f[k] for k in ("conexiones_entre_cuentas", "relaciones_entre_empresas", "empresas"))
    for nombre, valor in (("EMPRESAS_FORM", EMPRESAS), ("RELACIONES_FORM", RELACIONES), ("CONEXIONES_FORM", CONEXIONES)):
        mocker.patch.object(acc, nombre, valor, create=True)
    rel = lambda _id, contratista, folio: {"_id": _id, "answers": {  # noqa: E731
        fr["cliente_id"]: CLIENTE, fr["contratista_id"]: contratista, fr["folio"]: folio}}
    nueva = rel(REL_NUEVA, CONTRATISTA, "R-0004")
    relaciones = [nueva, rel(REL_VIEJA, vieja_contratista, "R-0001")]
    empresas = [{"_id": cuenta_id_en, "answers": {fe["cuenta_id"]: CUENTA}}]
    conexion = {"_id": "cnx", "answers": {fx["relacion_id"]: REL_VIEJA, fx["cuenta_remota"]: cuenta_remota,
                                          fx["estado"]: opt(estado)}}

    def find(form_id, match=None, one=False, **kw):
        if form_id == EMPRESAS:
            rows = [e for e in empresas if e["answers"][fe["cuenta_id"]] == match[f"answers.{fe['cuenta_id']}"]]
        else:
            ids = match[f"answers.{fr['contratista_id']}"]["$in"]
            rows = [r for r in relaciones if r["answers"][fr["cliente_id"]] == match[f"answers.{fr['cliente_id']}"]
                    and r["answers"][fr["contratista_id"]] in ids]
        return (rows[0] if rows else None) if one else rows

    mocker.patch.object(acc, "_ctr_find", side_effect=find)
    mocker.patch.object(acc, "_cnx_de_relacion",
                        side_effect=lambda rid: conexion if str(rid) == REL_VIEJA else None)
    return nueva


@pytest.mark.unit
@pytest.mark.target("_cnx_otra_relacion_conectada")
@pytest.mark.parametrize("vieja_contratista, estado, cuenta_remota, esperado", [
    (OTRA_EMPRESA, "Aceptada", CUENTA, "R-0001"),     # la cuenta ya está como otra empresa (CT-0001 vs CT-0003)
    (CONTRATISTA, "Aceptada", CUENTA, "R-0001"),      # misma empresa, relación duplicada
    (OTRA_EMPRESA, "Suspendida", CUENTA, "R-0001"),   # suspendida sigue siendo esa cuenta
    (OTRA_EMPRESA, "Invitada", CUENTA, None),         # nadie ha aceptado: gana el primero que canjea
    (CONTRATISTA, "Aceptada", "99", None),            # la otra relación es con otra cuenta
])
def test_canje_rechaza_una_segunda_relacion_del_mismo_cliente_con_la_misma_cuenta(
        accesos_no_api, mocker, vieja_contratista, estado, cuenta_remota, esperado):
    """
    Hallazgo 1 del ensayo: si el cliente ya está conectado con la cuenta del
    contratista por otra relación (Aceptada o Suspendida), el canje de una
    relación nueva se rechaza y dice cuál usar. Allá las dos relaciones serían
    el mismo par cliente/contratista y los contratos y documentos se iban por
    la vieja o se rechazaban. Si falla, se puede volver a armar una conexión
    que no sincroniza.
    """
    acc = accesos_no_api
    nueva = preparar(acc, mocker, vieja_contratista, estado, cuenta_remota)

    assert acc._cnx_otra_relacion_conectada(nueva, CUENTA) == esperado


@pytest.mark.unit
@pytest.mark.target("detalle_error")
def test_el_rechazo_de_la_otra_cuenta_llega_con_su_mensaje():
    """
    Ensayo del 2026-12-08: la liga usada dos veces se bloqueaba, pero la
    cuenta del contratista mostraba el diccionario crudo del error (o un
    "Error 400" en el front). Ahora se queda con el mensaje de la
    LKFException de la otra cuenta. Si falla, el usuario no sabe por qué no
    pudo conectar.
    """
    from lkf_addons.accesos.contratistas_sync import detalle_error

    lkf = {"code": 12, "error": {"exception": {"msg": ["La invitación no es válida o ya se usó."],
                                               "traceback": "Traceback ..."}}}
    assert detalle_error(lkf) == "La invitación no es válida o ya se usó."
    assert detalle_error({"error": "Sin conexión"}) == "Sin conexión"
    assert detalle_error({}, "<html>502</html>") == "<html>502</html>"


@pytest.mark.unit
@pytest.mark.target("_sync_in_decision_documento")
def test_el_contratista_recibe_el_motivo_del_rechazo_en_la_version(accesos_no_api, mocker):
    """
    Ensayo del 2026-12-08: el cliente rechazaba con motivo, pero en la cuenta
    del contratista la versión llegaba sin "Motivo del rechazo" (solo venía
    dentro de la aprobación) y su pantalla decía "Sin comentarios" (el
    comentario del cliente nunca viajaba). Ahora la decisión que llega deja el
    motivo en la última versión, igual que review_documento en la cuenta del
    cliente, y trae el hilo de comentarios. Si falla, el contratista no sabe
    qué corregir.
    """
    from lkf_addons.accesos.contratistas_contratos import opt

    acc = accesos_no_api
    f, fr = acc.ctr_f["documentos_de_cumplimiento"], acc.ctr_f["relaciones_entre_empresas"]
    mocker.patch.object(acc, "DOCUMENTOS_FORM", 201, create=True)
    mocker.patch.object(acc, "RELACIONES_FORM", 202, create=True)
    doc = {"_id": "doc", "answers": {
        f["dueno_empresa_id"]: CONTRATISTA,
        f["compartido_con"]: [{f["compartido_con_id"]: CLIENTE, f["compartido_con_nombre"]: "Cliente"}],
        f["versiones"]: [{f["version_numero"]: 1}],
    }}
    rel = {"_id": REL_VIEJA, "answers": {fr["cliente_id"]: CLIENTE}}
    mocker.patch.object(acc, "_ctr_get", side_effect=lambda form, _id: doc if form == 201 else rel)
    mocker.patch.object(acc, "ctr_empresa_propia", return_value={"_id": CONTRATISTA})
    patch = mocker.patch.object(acc, "_ctr_patch")

    def decidir(decision, motivo=None, comentarios=None):
        llega = {f["aprobacion_decision"]: opt(decision)}
        if motivo:
            llega[f["aprobacion_motivo"]] = motivo
        acc._sync_in_decision_documento(acc, REL_VIEJA, {"documento_id": "doc", "version": 1, "aprobacion": llega,
                                                         "comentarios": comentarios or []})
        return patch.call_args[0][2][f["versiones"]][-1]

    hilo = [{f["comentario_autor"]: "Revisor", f["comentario_fecha"]: "2026-12-08 16:02",
             f["comentario_texto"]: "La constancia está vencida"}]
    assert decidir("Rechazado", "La constancia está vencida", hilo)[f["version_motivo_rechazo"]] == "La constancia está vencida"
    assert patch.call_args[0][2][f["comentarios"]] == hilo, "El comentario del cliente no llegó al contratista"
    doc["answers"][f["versiones"]] = [{f["version_numero"]: 1, f["version_motivo_rechazo"]: "viejo"}]
    assert f["version_motivo_rechazo"] not in decidir("Aprobado")


@pytest.mark.unit
@pytest.mark.target("_sync_en_fondo")
def test_el_sync_de_documentos_no_detiene_la_respuesta(accesos_no_api):
    """
    Ensayo del 2026-12-08: aprobar o subir un documento esperaba a la cuenta
    del otro lado (10-20 s por llamada) y pasaba de los 60 s de Sanic: el front
    marcaba error aunque sí se guardaba. Ahora el sync corre en un hilo: la
    respuesta sale de inmediato, los pasos van en orden y si uno falla el
    siguiente igual corre. Si falla, vuelven los errores falsos por timeout.
    """
    import threading

    acc = accesos_no_api
    suelta, hechos, fin = threading.Event(), [], threading.Event()

    def lento(doc):
        suelta.wait(5)
        hechos.append(("lento", doc))
        raise RuntimeError("la otra cuenta no respondió")

    def despues(doc):
        hechos.append(("despues", doc))
        fin.set()

    acc._sync_en_fondo((lento, ("d1",), {}), (despues, ("d1",), {}))
    assert hechos == [], "El sync corrió antes de regresar la respuesta"
    suelta.set()
    assert fin.wait(5), "El segundo paso no corrió después del error del primero"
    assert hechos == [("lento", "d1"), ("despues", "d1")]


@pytest.mark.unit
@pytest.mark.target("_juntar_comentarios")
def test_los_comentarios_de_la_otra_cuenta_llegan_recortados():
    """
    Los comentarios llegan de la otra cuenta tal como ella los manda. Si
    falla, una cuenta conectada puede meter campos de más o textos enormes en
    los documentos de la otra.
    """
    from lkf_addons.accesos.contratistas_fields import CONTRATISTAS_FIELDS as F
    from lkf_addons.accesos.contratistas_sync import MAX_COMENTARIO, _juntar_comentarios

    f = F["documentos_de_cumplimiento"]
    mio = {f["comentario_autor"]: "yo@a.com", f["comentario_fecha"]: "2026-12-08 10:00:00", f["comentario_texto"]: "hola"}
    llega = {f["comentario_autor"]: "cli@b.com", f["comentario_fecha"]: "2026-12-08 11:00:00",
             f["comentario_texto"]: "x" * (MAX_COMENTARIO + 50), "otro_campo": "no"}
    hilo = _juntar_comentarios(f, [mio], [mio, llega, "basura"])
    assert hilo[0] == mio
    assert len(hilo) == 2, "Se repitió un comentario o entró algo que no es comentario"
    assert set(hilo[1]) == {f["comentario_autor"], f["comentario_fecha"], f["comentario_texto"]}
    assert len(hilo[1][f["comentario_texto"]]) == MAX_COMENTARIO

    from lkf_addons.accesos.contratistas_sync import MAX_COMENTARIOS

    propios = [{**mio, f["comentario_texto"]: f"m{i}"} for i in range(MAX_COMENTARIOS)]
    assert _juntar_comentarios(f, propios, [llega]) == propios, "Lo que llegó desplazó comentarios propios"


@pytest.mark.unit
@pytest.mark.target("_usuario")
def test_el_usuario_de_relacion_no_choca_entre_clientes_del_mismo_contratista():
    """
    Prueba del 2026-12-10 (pocsoter 17372 invita a seguridad 10): el username
    de LinkaForm es único en toda la plataforma y cada cliente empieza sus
    relaciones en R-0001. Con `sync-<cuenta>-<folio>` el segundo cliente
    quería crear `sync-10-r-0001`, que ya existía en josepato (126), y la
    conexión no se podía aceptar. Ahora el nombre lleva las dos cuentas.
    """
    from lkf_addons.accesos.contratistas_conexiones import _usuario

    assert _usuario("17372", "10", "R-0001") == "sync-17372-10-r-0001"
    assert _usuario("126", "10", "R-0001") != _usuario("17372", "10", "R-0001"), \
        "Dos clientes con el mismo folio generan el mismo usuario en el mismo contratista"
    assert _usuario("10", "17372", "R-0001") != _usuario("10", "126", "R-0001"), \
        "El contratista genera el mismo usuario para dos clientes"
    assert _usuario("10", "17372", "R-0001") != _usuario("17372", "10", "R-0001")
    assert len(_usuario("1" * 40, "2" * 40, "R-0001")) < 75
