# coding: utf-8

"""Contratistas · R-09: pruebas de espejo contra la cuenta (solo lectura).

Una relación es un solo registro que cada empresa ve desde su lado: el
cliente la ve en "Contratistas" y el contratista en "Clientes". Estas pruebas
toman relaciones reales de la cuenta activa y, simulando la empresa activa
(ctr_empresa_activa_id sale del usuario del JWT), revisan que:

- la lista de cada lado la trae, con la contraparte correcta y los mismos
  folio, estatus, contratos y % de cumplimiento;
- el detalle (get_relacion) es idéntico visto por el cliente y por el contratista;
- una empresa ajena no puede leerla;
- en una subcontratación, la cadena de arriba ve la hija (árbol y detalle),
  el subcontratista solo ve su relación y no la de arriba.

No escriben nada: se pueden correr contra la cuenta donde están instaladas las
formas de Contratistas (hoy josepato) con --allow-prod-integration. Solo existen
en Sanic: en addons salen SKIPPED.

    ./lkf workwith josepato   # deja activa la cuenta con las formas de contratistas
    LKF_BACK=sanic pytest contratistas/integration -m integration --allow-prod-integration
"""

import pytest

pytestmark = [pytest.mark.back("sanic"), pytest.mark.integration]

EMPRESA_INEXISTENTE = "690000000000000000000000"


# ------------------------------------------------------------------ datos


@pytest.fixture
def acc(accesos_api):
    if not getattr(accesos_api, "RELACIONES_FORM", None):
        pytest.skip("La forma Relaciones entre empresas no está instalada en la cuenta activa")
    return accesos_api


def _respuestas(acc, rec):
    f = acc.ctr_f["relaciones_entre_empresas"]
    a = rec.get("answers") or {}
    return {
        "id": str(rec["_id"]),
        "cliente": str(a.get(f["cliente_id"]) or ""),
        "contratista": str(a.get(f["contratista_id"]) or ""),
        "padre": str(a.get(f["relacion_padre_id"]) or ""),
    }


@pytest.fixture
def relaciones(acc):
    """Relaciones de la cuenta con cliente y contratista distintos."""
    rels = [_respuestas(acc, r) for r in acc._ctr_find(acc.RELACIONES_FORM, {})]
    rels = [r for r in rels if r["cliente"] and r["contratista"] and r["cliente"] != r["contratista"]]
    if not rels:
        pytest.skip("La cuenta no tiene relaciones entre empresas")
    return rels


@pytest.fixture
def directa(relaciones):
    r = next((r for r in relaciones if not r["padre"]), None)
    if not r:
        pytest.skip("La cuenta no tiene relaciones directas (sin relación padre)")
    return r


@pytest.fixture
def subcontratacion(relaciones):
    """(padre, hija): una relación con relación padre que exista en la cuenta."""
    por_id = {r["id"]: r for r in relaciones}
    for hija in relaciones:
        if hija["padre"] and hija["padre"] in por_id:
            return por_id[hija["padre"]], hija
    pytest.skip("La cuenta no tiene subcontrataciones (relación con relación padre)")


@pytest.fixture
def ajena(acc, relaciones):
    """Una empresa de la cuenta que no aparece en ninguna relación revisada."""
    usadas = {e for r in relaciones for e in (r["cliente"], r["contratista"])}
    for e in acc._ctr_find(acc.EMPRESAS_FORM, {}):
        if str(e["_id"]) not in usadas:
            return str(e["_id"])
    # Si todas participan, una empresa que no existe: el acceso solo compara ids.
    return EMPRESA_INEXISTENTE


def como(acc, mocker, empresa_id):
    """La empresa activa (la del usuario del JWT) pasa a ser empresa_id."""
    mocker.patch.object(acc, "ctr_empresa_activa_id", return_value=empresa_id)


def fila(acc, direccion, relacion_id):
    filas = acc.list_relaciones(direccion, limit=200)["items"]
    return next((x for x in filas if x["id"] == relacion_id), None)


# ------------------------------------------------------------------ espejo


@pytest.mark.target("list_relaciones", "rel_fila")
def test_la_misma_relacion_sale_en_contratistas_del_cliente_y_en_clientes_del_contratista(acc, mocker, directa):
    """
    El cliente ve la relación en su lista de Contratistas con el contratista
    como contraparte; el contratista la ve en Clientes con el cliente como
    contraparte. Folio, estatus, contratos y % de cumplimiento son los mismos.
    Si falla, cada lado ve datos distintos del mismo registro (o no la ve).
    """
    como(acc, mocker, directa["cliente"])
    del_cliente = fila(acc, "contratistas", directa["id"])
    assert del_cliente, "El cliente no ve la relación en su lista de Contratistas"
    assert fila(acc, "clientes", directa["id"]) is None, "El cliente no debe ver la relación en su lista de Clientes"

    como(acc, mocker, directa["contratista"])
    del_contratista = fila(acc, "clientes", directa["id"])
    assert del_contratista, "El contratista no ve la relación en su lista de Clientes"
    assert fila(acc, "contratistas", directa["id"]) is None, "El contratista no debe verla en su lista de Contratistas"

    assert del_cliente["contraparte"]["id"] == directa["contratista"]
    assert del_contratista["contraparte"]["id"] == directa["cliente"]
    for k in ("folio", "estatus", "num_contratos", "cumplimiento_pct"):
        assert del_cliente[k] == del_contratista[k], f"{k} distinto en cada lado: {del_cliente[k]!r} vs {del_contratista[k]!r}"


@pytest.mark.target("get_relacion", "rel_out")
def test_el_detalle_de_la_relacion_es_identico_desde_los_dos_lados(acc, mocker, directa):
    """
    get_relacion regresa el mismo registro al cliente y al contratista: mismas
    empresas en su papel (cliente / contratista), nivel, estatus, contratos,
    requerimientos asignados y %. Si falla, el detalle de R-05 cambia según
    quién lo abra.
    """
    como(acc, mocker, directa["cliente"])
    a = acc.get_relacion(directa["id"])
    como(acc, mocker, directa["contratista"])
    b = acc.get_relacion(directa["id"])
    assert a == b
    assert a["cliente"]["id"] == directa["cliente"] and a["contratista"]["id"] == directa["contratista"]


@pytest.mark.target("get_relacion", "_rel_visible_cadena")
def test_una_empresa_ajena_no_puede_leer_la_relacion(acc, mocker, directa, ajena):
    """
    Una empresa que no es cliente ni contratista (ni está arriba en la cadena)
    recibe "No tienes acceso". Si falla, cualquier empresa de la cuenta podría
    leer relaciones de otras.
    """
    como(acc, mocker, ajena)
    with pytest.raises(BaseException) as exc:
        acc.get_relacion(directa["id"])
    assert "acceso" in str(exc.value)
    assert fila(acc, "contratistas", directa["id"]) is None and fila(acc, "clientes", directa["id"]) is None


# ------------------------------------------------------------------ cadena


@pytest.mark.target("get_arbol_relacion", "_rel_visible_cadena")
def test_la_cadena_de_arriba_ve_la_subcontratacion_y_el_subcontratista_solo_la_suya(acc, mocker, subcontratacion):
    """
    En A → B → C (C subcontratado por B): A y B ven la hija en el árbol de la
    relación padre y pueden abrir su detalle; C la ve en sus Clientes y abre su
    detalle, pero no puede abrir la relación de arriba (A → B) ni su árbol.
    Si falla, el árbol de R-08 no muestra a los subcontratistas o un
    subcontratista ve relaciones que no son suyas.
    """
    padre, hija = subcontratacion
    assert hija["cliente"] == padre["contratista"], "La hija debe tener como cliente al contratista de la padre"

    for empresa in (padre["cliente"], padre["contratista"]):
        como(acc, mocker, empresa)
        arbol = acc.get_arbol_relacion(padre["id"])
        assert hija["id"] in [r["id"] for r in arbol], f"La empresa {empresa} no ve la subcontratación en el árbol"
        assert acc.get_relacion(hija["id"])["id"] == hija["id"]

    como(acc, mocker, hija["contratista"])
    assert fila(acc, "clientes", hija["id"]), "El subcontratista no ve la relación en sus Clientes"
    assert acc.get_relacion(hija["id"])["relacion_padre"] == padre["id"]
    with pytest.raises(BaseException):
        acc.get_relacion(padre["id"])
    with pytest.raises(BaseException):
        acc.get_arbol_relacion(padre["id"])


@pytest.mark.target("get_relacion", "rel_out")
def test_la_subcontratacion_se_ve_igual_desde_cada_empresa_de_la_cadena(acc, mocker, subcontratacion):
    """
    El detalle de la hija es el mismo registro para el cliente de arriba, el
    contratista intermedio y el subcontratista (nivel y relación padre
    incluidos). Si falla, la cadena muestra datos distintos según quién mira.
    """
    padre, hija = subcontratacion
    vistas = []
    for empresa in (padre["cliente"], hija["cliente"], hija["contratista"]):
        como(acc, mocker, empresa)
        vistas.append(acc.get_relacion(hija["id"]))
    assert vistas[0] == vistas[1] == vistas[2]
    assert vistas[0]["nivel"] >= 2 and vistas[0]["relacion_padre"] == padre["id"]
