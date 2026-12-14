"""Biolager und Bio-Artikel (0.37.3, Nr. 68).

Bio-Artikel nur ins Biolager, ins Biolager nur Bio-Artikel – beim Anfangsbestand, Wareneingang,
Korrektur als Zugang und als Ziel einer Umlagerung (B1–B3). Sperr-, Ausschuss- und
Produktionslager sind ausgenommen; Auslagern bleibt frei. Kennzeichen lassen sich trotz Bestand
ändern, VAMIREO nennt dann die betroffenen Lager (B4). Nur synthetische Daten.
"""

import uuid

import pytest
from sqlalchemy import select

from app.erp.models import ErpStockBalance
from tests.test_erp_buchungen import API, book, lager  # noqa: F401 – Fixture

pytestmark = pytest.mark.usefixtures("lager")


@pytest.fixture
def bio(lager):  # noqa: F811
    h, wh = lager["http"], lager["wh"]
    erik, leo = h["erik"], h["leo"]
    site_id = wh["ROH"]["site_id"]
    created = erik.post(
        f"{API}/warehouses",
        json={"site_id": site_id, "code": "BIO", "name": "Biolager", "is_organic": True},
    )
    assert created.status_code == 201, created.text
    assert created.json()["is_organic"] is True
    scrap = erik.post(
        f"{API}/warehouses",
        json={"site_id": site_id, "code": "AUS", "name": "Ausschuss", "kind": "scrap"},
    ).json()
    users = lager["users"]
    ids = [wh[c]["id"] for c in ("ROH", "PROD", "SPERR")] + [created.json()["id"], scrap["id"]]
    for user in ("lisa", "lars"):
        erik.put(f"{API}/assignments/{users[user]}", json={"warehouse_ids": ids})
    item = lager["item"]
    marked = leo.patch(
        f"{API}/items/{item['id']}", json={"version": item["version"], "is_organic": True}
    )
    assert marked.status_code == 200, marked.text
    assert marked.json()["is_organic"] is True
    assert marked.json()["organic_hint"] is None  # noch kein Bestand
    bins = dict(lager["bins"])
    bins["BIO/STANDARD"] = created.json()["bins"][0]["id"]
    bins["AUS/STANDARD"] = scrap["bins"][0]["id"]
    return {**lager, "bins": bins, "item": marked.json(), "bio_id": created.json()["id"]}


def test_bio_artikel_nur_ins_biolager(bio):
    h, b, item, r = bio["http"], bio["bins"], bio["item"], bio["reasons"]
    refused = book(h["leo"], "initial", item, b["ROH/STANDARD"], 10)
    assert refused.status_code == 422
    assert "KAFFEE-ROH-01 ist ein Bio-Artikel" in refused.json()["detail"]
    assert "ROH ROH ist kein Biolager" in refused.json()["detail"]
    assert book(h["leo"], "initial", item, b["BIO/STANDARD"], 100).status_code == 201

    receipt = {"reason_id": str(r["Wareneingang"]), "reference": "LS-0815"}
    assert book(h["lisa"], "receipt", item, b["ROH/STANDARD"], 5, **receipt).status_code == 422
    assert book(h["lisa"], "receipt", item, b["BIO/STANDARD"], 5, **receipt).status_code == 201

    plus = {"direction": "in", "reason_id": str(r["Korrektur"])}
    assert book(h["leo"], "correction", item, b["ROH/STANDARD"], 1, **plus).status_code == 422
    assert book(h["leo"], "correction", item, b["BIO/STANDARD"], 1, **plus).status_code == 201


def test_umlagern_nur_ins_biolager_ausser_sperr_ausschuss_produktion(bio):
    h, b, item = bio["http"], bio["bins"], bio["item"]
    assert book(h["leo"], "initial", item, b["BIO/STANDARD"], 50).status_code == 201
    refused = book(h["lisa"], "transfer", item, b["BIO/STANDARD"], 5, to_bin_id=b["ROH/A-01"])
    assert refused.status_code == 422
    assert "kein Biolager" in refused.json()["detail"]
    for target in ("SPERR/STANDARD", "PROD/STANDARD", "AUS/STANDARD"):
        moved = book(h["lisa"], "transfer", item, b["BIO/STANDARD"], 1, to_bin_id=b[target])
        assert moved.status_code == 201, (target, moved.text)
    # Freigabe aus dem Sperrlager: zurück nur ins Biolager
    back = book(h["lisa"], "transfer", item, b["SPERR/STANDARD"], 1, to_bin_id=b["ROH/STANDARD"])
    assert back.status_code == 422
    back = book(h["lisa"], "transfer", item, b["SPERR/STANDARD"], 1, to_bin_id=b["BIO/STANDARD"])
    assert back.status_code == 201
    # Auslagern ist nicht betroffen
    issue = book(
        h["lisa"], "issue", item, b["BIO/STANDARD"], 2, reason_id=str(bio["reasons"]["Verbrauch"])
    )
    assert issue.status_code == 201


def test_ins_biolager_nur_bio_artikel(bio):
    h, b, beutel, r = bio["http"], bio["bins"], bio["beutel"], bio["reasons"]
    refused = book(h["leo"], "initial", beutel, b["BIO/STANDARD"], 10)
    assert refused.status_code == 422
    assert "BIO Biolager ist ein Biolager" in refused.json()["detail"]
    assert "BEUTEL-250 ist nicht als Bio gekennzeichnet" in refused.json()["detail"]
    assert book(h["leo"], "initial", beutel, b["ROH/STANDARD"], 10).status_code == 201
    moved = book(h["lisa"], "transfer", beutel, b["ROH/STANDARD"], 1, to_bin_id=b["BIO/STANDARD"])
    assert moved.status_code == 422
    receipt = {"reason_id": str(r["Wareneingang"])}
    assert book(h["lisa"], "receipt", beutel, b["BIO/STANDARD"], 1, **receipt).status_code == 422
    # ausgenommene Lagerarten nehmen konventionelle Artikel weiter auf
    assert book(h["leo"], "initial", beutel, b["PROD/STANDARD"], 1).status_code == 201


def test_kennzeichen_trotz_bestand_mit_hinweis(bio, db):
    h, b, beutel, item = bio["http"], bio["bins"], bio["beutel"], bio["item"]
    erik, leo = h["erik"], h["leo"]
    assert book(leo, "initial", beutel, b["ROH/STANDARD"], 7).status_code == 201
    assert book(leo, "initial", item, b["BIO/STANDARD"], 3).status_code == 201

    # Artikel wird Bio, hat aber Bestand im ROH – erlaubt, mit Hinweis
    marked = leo.patch(
        f"{API}/items/{beutel['id']}", json={"version": beutel["version"], "is_organic": True}
    )
    assert marked.status_code == 200
    assert marked.json()["organic_hint"] == (
        "Bestand dieses Bio-Artikels liegt noch in Lagern ohne Bio-Kennzeichen: ROH ROH. "
        "Der Bestand bleibt; neue Einlagerungen nur ins Biolager."
    )
    balance = db.execute(
        select(ErpStockBalance.quantity).where(
            ErpStockBalance.bin_id == uuid.UUID(b["ROH/STANDARD"])
        )
    ).scalar()
    assert balance == 7

    # Biolager verliert sein Kennzeichen, obwohl Bio-Bestand darin liegt – Hinweis
    patched = erik.patch(f"{API}/warehouses/{bio['bio_id']}", json={"is_organic": False})
    assert patched.status_code == 200
    assert patched.json()["is_organic"] is False
    assert patched.json()["organic_hint"] == (
        "Im Lager liegt noch Bestand von Bio-Artikeln: KAFFEE-ROH-01. Der Bestand bleibt; "
        "Bio-Artikel werden künftig nur in ein Biolager eingelagert."
    )
    # ROH wird Biolager, obwohl dort konventioneller Bestand liegt – Hinweis
    roh = erik.patch(f"{API}/warehouses/{bio['wh']['ROH']['id']}", json={"is_organic": True})
    assert roh.json()["organic_hint"] is None  # BEUTEL-250 ist inzwischen Bio
    # ohne Änderung des Kennzeichens kein Hinweis
    renamed = erik.patch(f"{API}/warehouses/{bio['bio_id']}", json={"name": "Lager Bio"})
    assert renamed.json()["organic_hint"] is None


def test_nur_berechtigte_setzen_die_kennzeichen(bio):
    h, item = bio["http"], bio["item"]
    for name in ("lisa", "rita", "anna"):
        refused = h[name].patch(f"{API}/warehouses/{bio['bio_id']}", json={"is_organic": False})
        assert refused.status_code in (403, 404), name
        refused = h[name].patch(
            f"{API}/items/{item['id']}", json={"version": item["version"], "is_organic": False}
        )
        assert refused.status_code == 403, name
    assert h["leo"].get(f"{API}/items/{item['id']}").json()["is_organic"] is True
    listed = h["lisa"].get(f"{API}/warehouses").json()
    assert {w["code"]: w["is_organic"] for w in listed}["BIO"] is True
