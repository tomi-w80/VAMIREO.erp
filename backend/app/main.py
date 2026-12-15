import threading

from fastapi import FastAPI

from app import __version__
from app.api import (
    admin,
    departments,
    directory,
    health,
    mail,
    organization,
    permissions,
    profile,
    system,
)
from app.api import erp as erp_api
from app.auth import mfa_router
from app.auth import router as auth
from app.core.config import get_settings
from app.core.logging import AccessLogMiddleware, configure_logging
from app.core.origin import OriginCheckMiddleware
from app.core.security_headers import SecurityHeadersMiddleware
from app.mail.version_notice import announce_in_background


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    docs = settings.enable_api_docs
    app = FastAPI(
        title="VAMIREO.erp – API",
        version=__version__,
        docs_url="/api/docs" if docs else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if docs else None,
    )
    app.add_middleware(OriginCheckMiddleware, public_url=settings.public_url)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(AccessLogMiddleware)
    for module in (
        health,
        auth,
        mfa_router,
        admin,
        departments,
        directory,
        organization,
        permissions,
        mail,
        profile,
        system,
    ):
        app.include_router(module.router, prefix="/api")
    # VAMIREO.erp: jeder Endpunkt prüft Modulzugang und Rechte selbst (AUTH-ERP-001)
    app.include_router(erp_api.router, prefix="/api")
    app.include_router(health.info_router, prefix="/api")
    app.include_router(organization.public_router, prefix="/api")

    if settings.environment != "test":
        # Nach einem Update einmalig über die neue Version informieren (ADR 0008) –
        # im Hintergrund, damit der Start nie davon abhängt.
        @app.on_event("startup")
        def _announce_version() -> None:
            threading.Thread(target=announce_in_background, daemon=True).start()

        if settings.ldap == "ad":
            # AD-Konten regelmäßig mit der Gruppe abgleichen (Nr. 46)
            @app.on_event("startup")
            def _directory_sync() -> None:
                from app.auth.directory_sync import start_background_sync
                from app.db.session import get_sessionmaker

                start_background_sync(get_sessionmaker())

    return app


app = create_app()
