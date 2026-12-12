"""Point d'entrée FastAPI de l'API Life Pilot."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import api_router
from app.core.config import get_settings
from app.core.logging import CorrelationIdMiddleware, configure_logging


def create_app() -> FastAPI:
    """Construit l'application FastAPI et enregistre ses routeurs."""

    settings = get_settings()
    settings.require_jwt_key()
    configure_logging(settings.log_level, settings.environment)
    app = FastAPI(title=settings.app_name)
    app.add_middleware(CorrelationIdMiddleware)

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    app.include_router(api_router, prefix=settings.api_prefix)
    return app


app = create_app()
