"""Eigenes Profil, Passwort und Profilbild (AUTH-001, AUTH-008, SEC-003)."""

import io

import pytest
from PIL import Image
from sqlalchemy import select

from app.files import organization as ORG
from app.models import AuditEvent, AuthSession, Role
from app.stammdaten import photos
from tests import factories as f

NEW_PASSWORD = "Ganz-neues-Passwort-2026"  # noqa: S105


def image(fmt="PNG", exif: bytes | None = None) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (900, 600), (0, 105, 180)).save(
        buffer, format=fmt, **({"exif": exif} if exif else {})
    )
    return buffer.getvalue()


@pytest.fixture
def anna(db, client):
    user = f.user(db, "anna", Role.ERP_STOREKEEPER)
    group = f.group(db, "Tischlerei")
    f.user_in_group(db, user, group)
    f.user_in_group(db, user, f.group(db, "Garten"))
    from app.erp.models import ErpWarehouseGroup

    db.get(ErpWarehouseGroup, f.group(db, "Alt").id).is_active = False
    f.login(client, "anna")
    return user


# ------------------------------------------------------------------------------ Profil


def test_profile_shows_own_data_and_active_groups(client, db, anna):
    ORG.put(db, ORG.ORG_NAME, "Musterorganisation gGmbH", anna.id)
    db.commit()
    profile = client.get("/api/me/profile").json()
    assert profile["username"] == "anna" and profile["roles"] == ["Lager"]
    assert [g["name"] for g in profile["groups"]] == ["Garten", "Tischlerei"]
    assert profile["email"] is None and profile["has_avatar"] is False
    assert profile["organization_name"] == "Musterorganisation gGmbH"
    me = client.get("/api/auth/me").json()
    assert me["organization_name"] == "Musterorganisation gGmbH" and me["avatar_version"] is None


def test_profile_requires_login(client):
    assert client.get("/api/me/profile").status_code == 401
    assert client.get("/api/me/avatar").status_code == 401


def test_email_can_be_set_validated_and_removed(client, db, anna):
    saved = client.patch("/api/me/profile", json={"email": "Anna.Beispiel@Example.org"})
    assert saved.status_code == 200 and saved.json()["email"] == "anna.beispiel@example.org"
    assert client.patch("/api/me/profile", json={"email": "keine-adresse"}).status_code == 422
    assert client.patch("/api/me/profile", json={"email": ""}).json()["email"] is None
    # Prüfprotokoll nennt nur das Feld, nicht die Adresse (SEC-003)
    events = db.execute(
        select(AuditEvent).where(AuditEvent.action == "user.profile_updated")
    ).scalars()
    assert all(e.details == {"fields": ["email"]} for e in events)


# ---------------------------------------------------------------------------- Passwort


def test_password_change_keeps_this_session_and_ends_others(client, db, anna, make_client):
    other = make_client()
    f.login(other, "anna")
    assert other.get("/api/auth/me").status_code == 200

    body = {"current_password": f.PASSWORD, "new_password": NEW_PASSWORD}
    assert client.post("/api/me/password", json=body).status_code == 204
    assert client.get("/api/auth/me").status_code == 200  # diese Sitzung bleibt
    assert other.get("/api/auth/me").status_code == 401  # andere Geräte abgemeldet
    assert db.execute(select(AuthSession).where(AuthSession.user_id == anna.id)).scalars().all()

    fresh = make_client()
    assert (
        fresh.post("/api/auth/login", json={"username": "anna", "password": f.PASSWORD}).status_code
        == 401
    )
    f.login(fresh, "anna", NEW_PASSWORD)
    actions = {e.action for e in db.execute(select(AuditEvent)).scalars()}
    assert "user.password_changed" in actions


def test_password_change_rejects_wrong_weak_and_same(client, anna):
    url = "/api/me/password"
    wrong = client.post(url, json={"current_password": "falsch", "new_password": NEW_PASSWORD})
    assert wrong.status_code == 422 and "aktuelle Passwort" in wrong.json()["detail"]
    weak = client.post(url, json={"current_password": f.PASSWORD, "new_password": "kurz"})
    assert weak.status_code == 422
    same = client.post(url, json={"current_password": f.PASSWORD, "new_password": f.PASSWORD})
    assert same.status_code == 422
    # das alte Passwort gilt weiter
    assert (
        client.post(
            url, json={"current_password": f.PASSWORD, "new_password": NEW_PASSWORD}
        ).status_code
        == 204
    )


def test_password_change_is_rate_limited(client, anna):
    url = "/api/me/password"
    for _ in range(5):
        r = client.post(url, json={"current_password": "falsch", "new_password": NEW_PASSWORD})
        assert r.status_code == 422
    blocked = client.post(url, json={"current_password": f.PASSWORD, "new_password": NEW_PASSWORD})
    assert blocked.status_code == 429


def test_password_change_needs_csrf_token(client, anna):
    client.headers.pop("X-CSRF-Token", None)
    r = client.post(
        "/api/me/password", json={"current_password": f.PASSWORD, "new_password": NEW_PASSWORD}
    )
    assert r.status_code == 403


# --------------------------------------------------------------------------- Profilbild


def test_avatar_upload_reencoded_and_only_own(client, db, anna, make_client):
    exif = Image.Exif()
    exif[0x010F] = "Geheime-Kamera"
    up = client.put(
        "/api/me/avatar", files={"file": ("ich.jpg", image("JPEG", exif.tobytes()), "image/jpeg")}
    )
    assert up.status_code == 200 and up.json()["has_avatar"] is True
    got = client.get("/api/me/avatar")
    assert got.status_code == 200 and got.headers["content-type"] == "image/jpeg"
    assert "no-store" in got.headers["cache-control"]
    assert b"Geheime-Kamera" not in got.content  # Metadaten entfernt
    with Image.open(io.BytesIO(got.content)) as img:
        assert max(img.size) <= 512
    assert client.get("/api/auth/me").json()["avatar_version"]

    # Ein anderer Benutzer sieht über diesen Endpunkt nur sein eigenes (hier: kein) Bild
    f.user(db, "bernd", Role.ERP_STOREKEEPER)
    bernd = make_client()
    f.login(bernd, "bernd")
    assert bernd.get("/api/me/avatar").status_code == 404

    # Ersetzen löscht die alte Datei, Löschen entfernt das Bild
    db.refresh(anna)
    old = anna.avatar_file
    client.put("/api/me/avatar", files={"file": ("neu.png", image("PNG"), "image/png")})
    assert photos.photo_path(old) is None
    assert client.delete("/api/me/avatar").json()["has_avatar"] is False
    assert client.get("/api/me/avatar").status_code == 404


def test_avatar_rejects_non_images(client, anna):
    bad = client.put(
        "/api/me/avatar", files={"file": ("x.png", b"<script>alert(1)</script>", "image/png")}
    )
    assert bad.status_code == 422
    assert client.get("/api/me/profile").json()["has_avatar"] is False
