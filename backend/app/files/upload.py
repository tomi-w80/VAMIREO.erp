"""Hochgeladene Dateien mit Größengrenze einlesen."""

from fastapi import HTTPException, UploadFile, status


def read_upload(file: UploadFile, limit: int, what: str) -> bytes:
    """Liest höchstens ``limit`` Bytes; größere Dateien werden mit 413 abgewiesen."""
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"{what} ist zu groß (höchstens {limit // (1024 * 1024)} MiB).",
        )
    return data
