"""Organisationsdaten für Berichte: Name und Logo (DAT-004, UI-002)."""

import io
import uuid
from pathlib import Path

from PIL import Image, UnidentifiedImageError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import AppSetting, utcnow

ORG_NAME = "org_name"
ORG_LOGO = "org_logo"
#: Impressum (Text), öffentlich ohne Anmeldung abrufbar
IMPRINT = "imprint"
#: Datenschutzerklärung (Text), ebenfalls öffentlich
PRIVACY = "privacy"
MAX_IMPRINT = 20000
MAX_LOGO_BYTES = 5 * 1024 * 1024


class LogoError(ValueError):
    pass


def get(db: Session, key: str) -> str | None:
    row = db.get(AppSetting, key)
    return row.value if row else None


def put(db: Session, key: str, value: str | None, actor: uuid.UUID) -> None:
    row = db.get(AppSetting, key) or AppSetting(key=key)
    row.value, row.updated_at, row.updated_by = value, utcnow(), actor
    db.add(row)


def logo_path() -> Path:
    directory = Path(get_settings().files_dir) / "organization"
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    return directory / "logo.png"


def process_logo(raw: bytes) -> bytes:
    if len(raw) > MAX_LOGO_BYTES:
        raise LogoError("Das Logo ist größer als 5 MiB.")
    Image.MAX_IMAGE_PIXELS = 40_000_000
    try:
        with Image.open(io.BytesIO(raw)) as img:
            if img.format not in {"PNG", "JPEG", "WEBP"}:
                raise LogoError("Bitte ein Logo als PNG, JPG oder WebP hochladen.")
            img.load()
            img = img.convert("RGBA")
            img.thumbnail((1200, 400))
            out = io.BytesIO()
            img.save(out, format="PNG", optimize=True)  # ohne Metadaten
            return out.getvalue()
    except LogoError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError):
        raise LogoError("Die Datei ist kein gültiges Bild.") from None
