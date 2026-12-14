"""Prüfung und Ablage von Datei-Anhängen (DAT-001, DAT-002, DAT-003).

- Erlaubt (Whitelist): PDF, DOCX, XLSX, JPG, PNG. Der Typ wird am **Inhalt** erkannt, nicht am
  Dateinamen oder am vom Browser gemeldeten MIME-Typ; die Endung muss zum Inhalt passen.
- Office-Dateien mit Makros, auffällige ZIP-Strukturen (Pfadangaben, „Zip-Bomben“) und PDFs mit
  JavaScript/Startaktionen werden abgelehnt.
- Bilder werden ohne Metadaten (EXIF/GPS) neu kodiert.
- Virenprüfung über ClamAV (clamd, INSTREAM). Ist der Scanner nicht erreichbar, wird der Upload
  abgelehnt („fail closed“).
- Ablage unter zufälligem Namen außerhalb des Webverzeichnisses, Rechte 0600.
"""

import hashlib
import io
import os
import re
import secrets
import socket
import struct
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import get_settings

TYPES = {
    "pdf": ("application/pdf", (".pdf",)),
    "png": ("image/png", (".png",)),
    "jpeg": ("image/jpeg", (".jpg", ".jpeg")),
    "docx": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        (".docx",),
    ),
    "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", (".xlsx",)),
}
ALLOWED_TEXT = "PDF, DOCX, XLSX, JPG oder PNG"
MAX_ZIP_ENTRIES = 5000
MAX_ZIP_UNCOMPRESSED = 250 * 1024 * 1024
_NAME_RE = re.compile(r"^[0-9a-f]{32}\.bin$")


class UploadRejected(ValueError):
    """Datei wird nicht angenommen; Meldung ist für Benutzer gedacht (ohne Dateiinhalt)."""


class ScannerUnavailable(RuntimeError):
    pass


@dataclass
class CheckedFile:
    filename: str
    content_type: str
    data: bytes
    sha256: str
    scan_status: str


def sanitize_filename(name: str | None) -> str:
    name = unicodedata.normalize("NFC", (name or "").replace("\\", "/").split("/")[-1])
    name = "".join(ch for ch in name if unicodedata.category(ch)[0] != "C")
    name = re.sub(r'[<>:"|?*]', "_", name).strip(" .")
    if len(name) > 150:
        stem, dot, ext = name.rpartition(".")
        name = (stem[:140] + dot + ext[:9]) if dot else name[:150]
    return name or "datei"


def _check_zip(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            infos = archive.infolist()
    except zipfile.BadZipFile:
        raise UploadRejected("Die Datei ist beschädigt.") from None
    names = [i.filename for i in infos]
    if len(infos) > MAX_ZIP_ENTRIES or sum(i.file_size for i in infos) > MAX_ZIP_UNCOMPRESSED:
        raise UploadRejected("Die Datei ist ungewöhnlich aufgebaut und wird nicht angenommen.")
    if any(n.startswith("/") or ".." in n.split("/") for n in names):
        raise UploadRejected("Die Datei ist ungewöhnlich aufgebaut und wird nicht angenommen.")
    if any(n.lower().endswith("vbaproject.bin") for n in names):
        raise UploadRejected("Office-Dateien mit Makros sind nicht erlaubt.")
    if "[Content_Types].xml" in names:
        if "word/document.xml" in names:
            return "docx"
        if "xl/workbook.xml" in names:
            return "xlsx"
    raise UploadRejected(f"Dateityp nicht erlaubt. Erlaubt sind {ALLOWED_TEXT}.")


def detect_type(data: bytes) -> str:
    if data.startswith(b"%PDF-"):
        lowered = data.lower()
        if b"/javascript" in lowered or b"/launch" in lowered or b"/js " in lowered:
            raise UploadRejected("PDF-Dateien mit eingebetteten Skripten sind nicht erlaubt.")
        return "pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data.startswith(b"PK\x03\x04"):
        return _check_zip(data)
    raise UploadRejected(f"Dateityp nicht erlaubt. Erlaubt sind {ALLOWED_TEXT}.")


def _strip_image_metadata(data: bytes, kind: str) -> bytes:
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.load()
            img = ImageOps.exif_transpose(img)
            out = io.BytesIO()
            if kind == "jpeg":
                img.convert("RGB").save(out, format="JPEG", quality=92, optimize=True)
            else:
                img.save(out, format="PNG", optimize=True)
            return out.getvalue()
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError):
        raise UploadRejected("Das Bild ist beschädigt.") from None


def scan(data: bytes) -> str | None:
    """Prüft mit clamd. Liefert den Namen des Fundes oder None. Wirft ScannerUnavailable."""
    settings = get_settings()
    try:
        with socket.create_connection(
            (settings.clamav_host, settings.clamav_port), timeout=settings.clamav_timeout_seconds
        ) as conn:
            conn.sendall(b"zINSTREAM\0")
            for i in range(0, len(data), 65536):
                chunk = data[i : i + 65536]
                conn.sendall(struct.pack(">I", len(chunk)) + chunk)
            conn.sendall(struct.pack(">I", 0))
            response = b""
            while not response.endswith(b"\0"):
                part = conn.recv(4096)
                if not part:
                    break
                response += part
    except OSError as exc:
        raise ScannerUnavailable(str(exc)) from None
    text = response.rstrip(b"\0").decode("utf-8", "replace")
    if text.endswith("OK"):
        return None
    if text.endswith("FOUND"):
        return text.split(":", 1)[-1].removesuffix("FOUND").strip() or "unbekannt"
    raise ScannerUnavailable(text)


def check_upload(raw: bytes, original_name: str | None) -> CheckedFile:
    if not raw:
        raise UploadRejected("Die Datei ist leer.")
    filename = sanitize_filename(original_name)
    kind = detect_type(raw)
    content_type, extensions = TYPES[kind]
    if not filename.lower().endswith(extensions):
        raise UploadRejected("Die Dateiendung passt nicht zum Inhalt der Datei.")
    data = _strip_image_metadata(raw, kind) if kind in ("png", "jpeg") else raw

    settings = get_settings()
    if settings.malware_scan == "clamav":
        # Original prüfen (vor jeder Umwandlung)
        found = scan(raw)
        if found:
            raise UploadRejected(f"Die Datei wurde als Schadsoftware erkannt ({found}).")
        status = "clean"
    else:
        status = "not_scanned"
    return CheckedFile(filename, content_type, data, hashlib.sha256(data).hexdigest(), status)


def _dir() -> Path:
    directory = Path(get_settings().files_dir) / "attachments"
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    return directory


def store(data: bytes) -> str:
    name = f"{secrets.token_hex(16)}.bin"
    directory = _dir()
    tmp = directory / f".{name}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)
    tmp.replace(directory / name)
    return name


def path(name: str) -> Path | None:
    if not _NAME_RE.match(name or ""):
        return None
    p = _dir() / name
    return p if p.is_file() else None


def delete(name: str) -> None:
    p = path(name)
    if p is not None:
        p.unlink(missing_ok=True)
