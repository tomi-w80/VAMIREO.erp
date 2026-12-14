# Windows-Anmeldung (HL-403, ADR 0020): python-gssapi wird gegen MIT Kerberos gebaut. Compiler und
# Header bleiben in dieser Stufe; ins fertige Image kommt nur das gebaute Paket.
FROM python:3.12-slim AS gssapi-build
ENV PIP_NO_CACHE_DIR=1 PIP_DEFAULT_TIMEOUT=120 PIP_RETRIES=10
RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc libkrb5-dev \
    && rm -rf /var/lib/apt/lists/*
RUN pip wheel --wheel-dir /wheels "gssapi>=1.12,<2"

FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    PIP_DEFAULT_TIMEOUT=120 PIP_RETRIES=10
WORKDIR /app

# Sicherheitsupdates der Systempakete beim Bauen (HL-601: Trivy prüft das fertige Image);
# libgssapi-krb5-2 prüft die Kerberos-Tickets der Windows-Anmeldung
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && apt-get install -y --no-install-recommends libgssapi-krb5-2 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=gssapi-build /wheels /wheels
RUN pip install /wheels/*.whl && rm -rf /wheels

RUN groupadd --system app && useradd --system --gid app --home /app app

# VERSION und CHANGELOG.md aus dem Wurzelverzeichnis (Build-Kontext „root“, siehe compose.yaml)
COPY --from=root VERSION CHANGELOG.md /
COPY pyproject.toml ./
COPY app ./app
RUN pip install .

COPY alembic.ini ./
COPY --chmod=755 docker-entrypoint.sh ./
COPY migrations ./migrations

# Lesbar für den Benutzer app, auch wenn die Arbeitskopie auf dem Server nur für root lesbar ist
# (z. B. nach git checkout mit umask 077, Update aus 0.5.2)
RUN mkdir -p /data/files && chown app:app /data/files \
    && chmod -R a+rX /app /VERSION /CHANGELOG.md
USER app

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health/ready', timeout=4).status == 200 else 1)"

ENTRYPOINT ["./docker-entrypoint.sh"]
# Weitergeleitete Header (X-Forwarded-For/-Proto) nur von LH_TRUSTED_PROXIES glauben – in Compose
# ist das der Proxy-Container (HL-504). Ohne Angabe: nur 127.0.0.1.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips \"${LH_TRUSTED_PROXIES:-127.0.0.1}\""]
