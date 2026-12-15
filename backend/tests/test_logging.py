"""SEC-003 / AT-16: Query-Parameter und Inhalte dürfen nicht ins Server-Log."""

import logging

from fastapi.testclient import TestClient

from app.main import create_app


def _server_log(caplog) -> str:
    # "httpx" ist der Test-Client (Browser-Seite), nicht der Server.
    return "\n".join(r.getMessage() for r in caplog.records if not r.name.startswith("httpx"))


def test_query_string_not_logged(caplog):
    client = TestClient(create_app())
    with caplog.at_level(logging.DEBUG):
        client.get("/api/health?name=Monika+Meyer")
    log = _server_log(caplog)
    assert "path=/api/health" in log
    assert "Monika" not in log
