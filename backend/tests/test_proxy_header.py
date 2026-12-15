"""Sicherheits-Header im Proxy-Container (HL-410, TA-X01).

nginx vererbt `add_header` nicht in `location`-Blöcke, die selbst `add_header` setzen. Deshalb muss
jeder solche Block die Header-Datei erneut einbinden – sonst fehlen dort CSP und Co. Diese Tests
prüfen die ausgelieferte Konfiguration und die Prüfregel selbst an einem Gegenbeispiel.
"""

import re
from pathlib import Path

import pytest

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
NGINX = FRONTEND / "nginx.conf"
HEADERS = FRONTEND / "docker" / "security-headers.conf"
INCLUDE = "include /etc/nginx/vamireo/security-headers.conf;"

pytestmark = pytest.mark.skipif(not NGINX.exists(), reason="Frontend nicht im Arbeitsbereich")


def blocks(conf: str) -> list[tuple[str, str]]:
    """`location`-Blöcke als (Kopf, Inhalt); verschachtelte Blöcke gibt es hier nicht."""
    return [(m[1].strip(), m[2]) for m in re.finditer(r"location\s+([^{]+)\{([^}]*)\}", conf)]


def blocks_missing_headers(conf: str) -> list[str]:
    return [head for head, body in blocks(conf) if "add_header" in body and INCLUDE not in body]


def header_values() -> dict[str, str]:
    found = re.findall(r'add_header\s+(\S+)\s+"([^"]*)"', HEADERS.read_text())
    return {name.lower(): value for name, value in found}


def test_server_block_includes_headers():
    conf = NGINX.read_text()
    server_level = re.sub(r"location\s+[^{]+\{[^}]*\}", "", conf)
    assert INCLUDE in server_level


def test_every_location_with_own_headers_includes_security_headers():
    assert blocks_missing_headers(NGINX.read_text()) == []


def test_rule_detects_location_without_include():
    bad = 'server {\n  location /x/ {\n    add_header Cache-Control "no-cache";\n  }\n}'
    assert blocks_missing_headers(bad) == ["/x/"]


def test_csp_allows_only_own_origin_and_no_framing():
    values = header_values()
    csp = values["content-security-policy"]
    assert "default-src 'self'" in csp
    assert "frame-ancestors 'none'" in csp
    assert "unsafe-inline" not in csp
    assert "unsafe-eval" not in csp
    assert "http:" not in csp and "https:" not in csp
    assert values["x-content-type-options"] == "nosniff"
    assert values["x-frame-options"] == "DENY"
    assert values["referrer-policy"] == "no-referrer"
    # Kamera nur für den eigenen Kamera-Scan, Mikrofon und Standort gesperrt
    assert "camera=(self)" in values["permissions-policy"]
    assert "microphone=()" in values["permissions-policy"]
    assert "geolocation=()" in values["permissions-policy"]


def test_hsts_only_in_front_nginx():
    # HSTS setzt der vorgeschaltete nginx der Einrichtung (HL-503), nicht der Container.
    assert "strict-transport-security" not in header_values()


def test_api_does_not_pass_backend_headers_twice():
    api = dict(blocks(NGINX.read_text()))["/api/"]
    for name in ("X-Frame-Options", "X-Content-Type-Options", "Referrer-Policy"):
        assert f"proxy_hide_header {name};" in api
    assert "add_header" not in api  # erbt die Header des Server-Blocks
