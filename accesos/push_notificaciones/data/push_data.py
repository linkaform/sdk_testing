# coding: utf-8
"""Datos de referencia de push notifications (Expo)."""

TOKEN_A = "ExponentPushToken[aaaaaaaaaaaaaaaaaaaaaa]"
TOKEN_B = "ExponentPushToken[bbbbbbbbbbbbbbbbbbbbbb]"
TOKEN_INVALIDO = "fcm:abc123"

PASE_ID = "675a1f3c9b2e4a0012ab34cd"
FOLIO = "PE/261215-0001"
USER_VISITADO = "15864"
USER_OTRO_VISITADO = "15865"


class FakeCouch:
    """CouchDB en memoria: get/save/delete por _id, como couchdb.Database."""

    def __init__(self, name, docs=None):
        self.name = name
        self.docs = {d["_id"]: dict(d) for d in (docs or [])}

    def get(self, _id):
        doc = self.docs.get(_id)
        return dict(doc) if doc else None

    def save(self, doc):
        self.docs[doc["_id"]] = dict(doc)
        return doc["_id"], "1-x"

    def delete(self, doc):
        self.docs.pop(doc["_id"], None)


class FakeCouchServer:
    """Reemplazo de get_couch_user_db: una FakeCouch por nombre."""

    def __init__(self, dbs=None):
        self.dbs = dbs or {}

    def __call__(self, name):
        return self.dbs.setdefault(name, FakeCouch(name))
