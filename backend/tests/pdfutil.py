"""Hilfsfunktionen zum Prüfen erzeugter PDFs in Tests."""

import base64
import re
import zlib


def pdf_text(content: bytes) -> str:
    """Rohtext aller (ggf. komprimierten) Inhaltsströme – reicht zum Suchen nach Texten."""
    out = []
    for raw in re.findall(rb"stream\r?\n(.*?)\s*endstream", content, re.S):
        data = raw.strip()
        if data.endswith(b"~>"):  # ReportLab: ASCII85, dann Flate
            data = base64.a85decode(data[:-2].replace(b"\n", b""))
        try:
            out.append(zlib.decompress(data).decode("latin-1"))
        except zlib.error:
            out.append(data.decode("latin-1"))
    return "\n".join(out)


def page_count(content: bytes) -> int:
    return len(re.findall(rb"/Type /Page\b", content))
