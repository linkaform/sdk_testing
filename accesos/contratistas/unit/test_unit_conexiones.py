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


def relacion_que_estorba(acc, mocker, vieja_contratista, estado, cuenta_remota=CUENTA):
    """
    Hallazgo 1 del ensayo: si el cliente ya está conectado con la cuenta del
    contratista por otra relación (Aceptada o Suspendida), el canje de una
    relación nueva se rechaza y dice cuál usar. Allá las dos relaciones serían
    el mismo par cliente/contratista y los contratos y documentos se iban por
    la vieja o se rechazaban. Si falla, se puede volver a armar una conexión
    que no sincroniza. Regresa el folio de la relación vieja, o None.
    """
    nueva = preparar(acc, mocker, vieja_contratista, estado, cuenta_remota)
    return acc._cnx_otra_relacion_conectada(nueva, CUENTA)


@pytest.mark.unit
@pytest.mark.target("_cnx_otra_relacion_conectada")
def test_canje_rechaza_si_la_cuenta_ya_esta_conectada_como_otra_empresa(accesos_no_api, mocker):
    """La misma cuenta dada de alta dos veces (CT-0001 y CT-0003)."""
    assert relacion_que_estorba(accesos_no_api, mocker, OTRA_EMPRESA, "Aceptada") == "R-0001"


@pytest.mark.unit
@pytest.mark.target("_cnx_otra_relacion_conectada")
def test_canje_rechaza_una_relacion_duplicada_con_la_misma_empresa(accesos_no_api, mocker):
    """Dos relaciones del cliente con la misma empresa."""
    assert relacion_que_estorba(accesos_no_api, mocker, CONTRATISTA, "Aceptada") == "R-0001"


@pytest.mark.unit
@pytest.mark.target("_cnx_otra_relacion_conectada")
def test_canje_rechaza_si_la_otra_relacion_esta_suspendida(accesos_no_api, mocker):
    """Suspendida sigue siendo esa cuenta."""
    assert relacion_que_estorba(accesos_no_api, mocker, OTRA_EMPRESA, "Suspendida") == "R-0001"


@pytest.mark.unit
@pytest.mark.target("_cnx_otra_relacion_conectada")
def test_canje_pasa_si_la_otra_relacion_solo_esta_invitada(accesos_no_api, mocker):
    """Nadie ha aceptado: gana el primero que canjea."""
    assert relacion_que_estorba(accesos_no_api, mocker, OTRA_EMPRESA, "Invitada") is None


@pytest.mark.unit
@pytest.mark.target("_cnx_otra_relacion_conectada")
def test_canje_pasa_si_la_otra_relacion_es_con_otra_cuenta(accesos_no_api, mocker):
    """La relación vieja está conectada con la cuenta 99."""
    assert relacion_que_estorba(accesos_no_api, mocker, CONTRATISTA, "Aceptada", "99") is None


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
    assert patch.call_args[0][2][f["comentarios"]] == [
        {**hilo[0], f["comentario_cliente_id"]: CLIENTE}], "Llega y dice de qué cliente es, para no mostrárselo a otro"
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


# ------------------------------------------- mismo _id de empresa (12-14)

NUEVO = "6900000000000000000000a9"   # _id de la empresa propia en la cuenta del contratista
SUB = "6900000000000000000000b1"
F_EMP, F_REL, F_CTR, F_DOC, F_CUM, F_EMPL = 101, 102, 104, 105, 106, 107


def cuenta_cliente(acc, mocker, ocupado=None):
    """126 con el contratista dado de alta con nuestro _id (CONTRATISTA) y todo
    lo que lo referencia. Regresa (registros por forma, sync_yo_remoto)."""
    from types import SimpleNamespace

    F = acc.ctr_f
    fe, fr, fc = F["empresas"], F["relaciones_entre_empresas"], F["contratos_de_servicio"]
    fd, fcu, fem = F["documentos_de_cumplimiento"], F["cumplimiento_de_requerimientos"], F["empleados"]
    for nombre, valor in (("EMPRESAS_FORM", F_EMP), ("RELACIONES_FORM", F_REL), ("CONTRATOS_FORM", F_CTR),
                          ("DOCUMENTOS_FORM", F_DOC), ("CUMPLIMIENTO_FORM", F_CUM),
                          ("MANTENIMIENTOS_FORM", None), ("SANCIONES_FORM", None)):
        mocker.patch.object(acc, nombre, valor, create=True)
    mocker.patch.object(acc, "Employee", SimpleNamespace(EMPLEADOS=F_EMPL), create=True)
    mocker.patch.object(acc, "AF", SimpleNamespace(ACTIVOS_FIJOS=None), create=True)
    empresa = {"_id": CONTRATISTA, "answers": {fe["folio"]: "CT-0001", fe["razon_social"]: "Transportes"}}
    datos = {
        F_REL: [{"_id": "rel", "answers": {fr["cliente_id"]: CLIENTE, fr["contratista_id"]: CONTRATISTA}},
                {"_id": "sub", "answers": {fr["cliente_id"]: CONTRATISTA, fr["contratista_id"]: SUB}}],
        F_CTR: [{"_id": "ctr", "answers": {fc["cliente_id"]: CLIENTE, fc["contratista_id"]: CONTRATISTA}},
                {"_id": "ajeno", "answers": {fc["cliente_id"]: CLIENTE, fc["contratista_id"]: SUB}}],
        F_DOC: [{"_id": "doc", "answers": {fd["dueno_empresa_id"]: CONTRATISTA,
                                           fd["compartido_con"]: [{fd["compartido_con_id"]: CLIENTE}]}},
                {"_id": "doc_sub", "answers": {fd["dueno_empresa_id"]: SUB,
                                               fd["compartido_con"]: [{fd["compartido_con_id"]: CONTRATISTA},
                                                                      {fd["compartido_con_id"]: CLIENTE}],
                                               fd["aprobaciones"]: [{fd["aprobacion_cliente_id"]: CONTRATISTA}]}}],
        F_CUM: [{"_id": "fila", "answers": {fcu["sujeto_empresa_id"]: CONTRATISTA}}],
        F_EMPL: [{"_id": "cesar", "answers": {fem["empresa_id"]: CONTRATISTA}}],
    }
    mocker.patch.object(acc, "_ctr_get", side_effect=lambda form, _id: empresa if (form, str(_id)) == (F_EMP, CONTRATISTA) else None)
    mocker.patch.object(acc, "_ctr_find", side_effect=lambda form, match=None, **kw: datos.get(form, []))
    mocker.patch.object(acc, "cr", mocker.Mock(find_one=mocker.Mock(return_value=ocupado)), create=True)
    yo = mocker.Mock()
    mocker.patch.object(acc, "sync_yo_remoto", return_value=yo)
    return empresa, yo


@pytest.mark.unit
@pytest.mark.target("cnx_cambiar_id_empresa")
def test_el_cliente_adopta_el_id_de_la_empresa_del_contratista(accesos_no_api, mocker):
    """
    Junta del 2026-12-11 (Pato): el contrato debe traer los mismos ids en las
    dos cuentas, pero contratista_id era el CT del cliente en una y la empresa
    propia en la otra. Al conectarse, el cliente le pone a su CT el _id de la
    empresa del contratista y repunta relaciones (también donde es cliente de
    un subcontratista), contratos, documentos (dueño, compartido y
    aprobaciones), cumplimiento y empleados. Si falla, quedan referencias al
    CT viejo y esos registros dejan de verse en Contratistas.
    """
    acc = accesos_no_api
    F = acc.ctr_f
    fe, fr, fc = F["empresas"], F["relaciones_entre_empresas"], F["contratos_de_servicio"]
    fd = F["documentos_de_cumplimiento"]
    empresa, yo = cuenta_cliente(acc, mocker)

    simulado = acc.cnx_cambiar_id_empresa(CONTRATISTA, NUEVO, "10", simular=True)
    assert simulado["registros"] == 7
    assert not yo.method_calls, "simular escribió en la cuenta"

    acc.cnx_cambiar_id_empresa(CONTRATISTA, NUEVO, "10")
    yo.upsert.assert_called_once_with(F_EMP, NUEVO, {**empresa["answers"], fe["cuenta_id"]: "10"}, "cambiar_id_empresa")
    escritos = {c.args[1]: c.args[2] for c in yo.reemplazar.call_args_list}
    assert set(escritos) == {"rel", "sub", "ctr", "doc", "doc_sub", "fila", "cesar"}, "Se tocó un registro ajeno"
    assert escritos["rel"][fr["contratista_id"]] == NUEVO and escritos["rel"][fr["cliente_id"]] == CLIENTE
    assert escritos["sub"][fr["cliente_id"]] == NUEVO
    assert escritos["ctr"][fc["contratista_id"]] == NUEVO
    assert [x[fd["compartido_con_id"]] for x in escritos["doc_sub"][fd["compartido_con"]]] == [NUEVO, CLIENTE]
    assert escritos["doc_sub"][fd["aprobaciones"]][0][fd["aprobacion_cliente_id"]] == NUEVO
    assert escritos["doc_sub"][fd["dueno_empresa_id"]] == SUB
    yo.borrar.assert_called_once_with([CONTRATISTA])
    nombres = [c[0] for c in yo.method_calls]
    assert nombres[0] == "upsert" and nombres[-1] == "borrar", "El CT viejo se borró antes de repuntar"


def cambiar_id_ocupado(acc, mocker, answers, form_id=F_EMP, folio_viejo="CT-0001", **registro):
    """
    El _id llega de la otra cuenta y aquí ya lo usa otro registro: el upsert
    lo reemplazaría. Solo se acepta si es la misma empresa a medio cambiar
    (reintento tras una falla): viva, no propia, de esa misma cuenta y con el
    mismo folio, no vacío. Si falla, una cuenta conectada puede pisar
    cualquier registro del cliente o juntar sus datos con otra empresa.
    """
    fe = acc.ctr_f["empresas"]
    ocupado = {"form_id": form_id, "answers": {fe[k]: v for k, v in answers.items()}, **registro}
    empresa, yo = cuenta_cliente(acc, mocker, ocupado=ocupado)
    empresa["answers"][fe["folio"]] = folio_viejo
    return yo


def revisar_que_no_lo_pisa(acc, yo):
    with pytest.raises(Exception) as e:
        acc.cnx_cambiar_id_empresa(CONTRATISTA, NUEVO, "10")
    assert "ya lo usa otro registro" in str(e.value)
    assert not yo.method_calls


@pytest.mark.unit
@pytest.mark.target("cnx_cambiar_id_empresa")
def test_cambiar_id_no_pisa_un_registro_de_otra_forma(accesos_no_api, mocker):
    """El _id lo usa una relación, no una empresa."""
    revisar_que_no_lo_pisa(accesos_no_api, cambiar_id_ocupado(accesos_no_api, mocker, {}, form_id=F_REL))


@pytest.mark.unit
@pytest.mark.target("cnx_cambiar_id_empresa")
def test_cambiar_id_no_pisa_otra_empresa(accesos_no_api, mocker):
    """El folio es de otra empresa."""
    yo = cambiar_id_ocupado(accesos_no_api, mocker, {"folio": "CT-0009", "cuenta_id": "10"})
    revisar_que_no_lo_pisa(accesos_no_api, yo)


@pytest.mark.unit
@pytest.mark.target("cnx_cambiar_id_empresa")
def test_cambiar_id_no_revive_una_empresa_borrada(accesos_no_api, mocker):
    """Mismo folio y cuenta, pero está borrada."""
    yo = cambiar_id_ocupado(accesos_no_api, mocker, {"folio": "CT-0001", "cuenta_id": "10"}, deleted_at=1)
    revisar_que_no_lo_pisa(accesos_no_api, yo)


@pytest.mark.unit
@pytest.mark.target("cnx_cambiar_id_empresa")
def test_cambiar_id_no_pisa_una_empresa_de_otra_cuenta(accesos_no_api, mocker):
    """Mismo folio, pero ligada a la cuenta 99."""
    yo = cambiar_id_ocupado(accesos_no_api, mocker, {"folio": "CT-0001", "cuenta_id": "99"})
    revisar_que_no_lo_pisa(accesos_no_api, yo)


@pytest.mark.unit
@pytest.mark.target("cnx_cambiar_id_empresa")
def test_cambiar_id_no_pisa_la_empresa_propia(accesos_no_api, mocker):
    """La empresa propia del cliente nunca es la del contratista."""
    yo = cambiar_id_ocupado(accesos_no_api, mocker, {"folio": "CT-0001", "cuenta_id": "10", "es_propia": "si"})
    revisar_que_no_lo_pisa(accesos_no_api, yo)


@pytest.mark.unit
@pytest.mark.target("cnx_cambiar_id_empresa")
def test_cambiar_id_no_toma_dos_folios_vacios_como_la_misma_empresa(accesos_no_api, mocker):
    """Sin folio en ninguna de las dos no se puede saber si es la misma."""
    yo = cambiar_id_ocupado(accesos_no_api, mocker, {"cuenta_id": "10"}, folio_viejo="")
    revisar_que_no_lo_pisa(accesos_no_api, yo)


@pytest.mark.unit
@pytest.mark.target("cnx_cambiar_id_empresa")
def test_cambiar_id_se_puede_reintentar_si_se_quedo_a_medias(accesos_no_api, mocker):
    """Es la misma empresa: no se vuelve a crear, se repunta lo que falta y se borra la vieja."""
    yo = cambiar_id_ocupado(accesos_no_api, mocker, {"folio": "CT-0001", "cuenta_id": "10"})
    accesos_no_api.cnx_cambiar_id_empresa(CONTRATISTA, NUEVO, "10")
    yo.upsert.assert_not_called()
    assert yo.reemplazar.call_count == 7
    yo.borrar.assert_called_once_with([CONTRATISTA])


def revisar_que_no_cambia_una_empresa_ajena(acc, mocker, **viejo):
    """
    El cambio solo aplica al CT del contratista que se conecta: nunca a la
    empresa propia del cliente ni a una empresa ya ligada a otra cuenta. Si
    falla, una cuenta conectada puede renombrar empresas ajenas.
    """
    fe = acc.ctr_f["empresas"]
    empresa, yo = cuenta_cliente(acc, mocker)
    empresa["answers"].update({fe[k]: v for k, v in viejo.items()})
    with pytest.raises(Exception) as e:
        acc.cnx_cambiar_id_empresa(CONTRATISTA, NUEVO, "10")
    assert "no es la de la cuenta del contratista" in str(e.value)
    assert not yo.method_calls


@pytest.mark.unit
@pytest.mark.target("cnx_cambiar_id_empresa")
def test_cambiar_id_no_toca_la_empresa_propia_del_cliente(accesos_no_api, mocker):
    """La empresa a cambiar es la propia."""
    revisar_que_no_cambia_una_empresa_ajena(accesos_no_api, mocker, es_propia="si")


@pytest.mark.unit
@pytest.mark.target("cnx_cambiar_id_empresa")
def test_cambiar_id_no_toca_una_empresa_ligada_a_otra_cuenta(accesos_no_api, mocker):
    """La empresa a cambiar ya es de la cuenta 99."""
    revisar_que_no_cambia_una_empresa_ajena(accesos_no_api, mocker, cuenta_id="99")
