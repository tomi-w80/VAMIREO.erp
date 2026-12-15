"""Profilfotos (KL-002, DAT-002, DAT-003).

- Inhalt wird mit Pillow tatsächlich als Bild geöffnet (nicht nur Dateiendung/MIME geprüft).
- Erlaubt: JPEG, PNG, WebP. Schutz gegen „Decompression Bombs“ über Pixelgrenze.
- Das Bild wird neu kodiert (JPEG, begrenzte Kantenlänge) – dabei entfallen EXIF-/GPS-Metadaten
  und eventuell angehängte fremde Inhalte.
- Ablage mit zufälligem Dateinamen außerhalb des Webverzeichnisses; Auslieferung nur über die API.
"""

import io
import os
import re
import secrets
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import get_settings

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
_NAME_RE = re.compile(r"^[0-9a-f]{32}\.jpg$")


class PhotoError(ValueError):
    pass


def process_photo(content: bytes) -> bytes:
    settings = get_settings()
    if len(content) > settings.photo_max_bytes:
        raise PhotoError(
            f"Das Bild ist größer als {settings.photo_max_bytes // (1024 * 1024)} MiB."
        )
    Image.MAX_IMAGE_PIXELS = settings.photo_max_pixels
    invalid = PhotoError("Die Datei ist kein gültiges Bild (erlaubt: JPG, PNG, WebP).")
    try:
        with Image.open(io.BytesIO(content)) as probe:
            if probe.format not in ALLOWED_FORMATS:
                raise invalid
            probe.verify()
        with Image.open(io.BytesIO(content)) as img:
            width, height = img.size
            if width * height > settings.photo_max_pixels:
                raise PhotoError("Das Bild hat zu viele Pixel.")
            img = ImageOps.exif_transpose(img)
            if img.mode in ("RGBA", "LA", "P"):
                img = img.convert("RGBA")
                background = Image.new("RGB", img.size, (255, 255, 255))
                background.paste(img, mask=img.getchannel("A"))
                img = background
            else:
                img = img.convert("RGB")
            img.thumbnail((settings.photo_size_px, settings.photo_size_px))
            out = io.BytesIO()
            img.save(out, format="JPEG", quality=85, optimize=True)  # ohne EXIF
            return out.getvalue()
    except PhotoError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError):
        raise invalid from None


def _photo_dir() -> Path:
    directory = Path(get_settings().files_dir) / "photos"
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    return directory


def store_photo(data: bytes) -> str:
    name = f"{secrets.token_hex(16)}.jpg"
    directory = _photo_dir()
    tmp = directory / f".{name}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)
    tmp.replace(directory / name)
    return name


def photo_path(name: str | None) -> Path | None:
    """Liefert den Pfad nur für gültige, von uns erzeugte Dateinamen (kein Path Traversal)."""
    if not name or not _NAME_RE.match(name):
        return None
    path = _photo_dir() / name
    return path if path.is_file() else None


def delete_photo(name: str | None) -> None:
    path = photo_path(name)
    if path is not None:
        path.unlink(missing_ok=True)
