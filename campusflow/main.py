import os
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from . import events, organizer, registrations
from .db import database_path, make_engine
from .dependencies import get_profile
from .models import Profile
from .schemas import ProfileView


def create_app(db_path: Path | None = None, *, demo_identity: bool | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        path = db_path if db_path is not None else database_path()
        app.state.engine = make_engine(path)
        app.state.demo_identity = (
            demo_identity if demo_identity is not None
            else os.getenv("CAMPUSFLOW_DEMO_IDENTITY", "").strip().lower() == "true"
        )
        try:
            yield
        finally:
            app.state.engine.dispose()

    app = FastAPI(
        title="CampusFlow | VIT Vellore Student Events",
        description=(
            "Local student events demo. Use Authorize to select a seeded demo profile. "
            "Datetimes need an explicit UTC offset and are returned in IST (+05:30)."
        ),
        version="1.0.0",
        lifespan=lifespan,
    )
    app.include_router(events.router)
    app.include_router(registrations.router)
    app.include_router(organizer.router)

    @app.get("/profiles/me", tags=["Profiles"])
    def profile_me(profile: Annotated[Profile, Depends(get_profile)]) -> ProfileView:
        return ProfileView.model_validate(profile)

    @app.exception_handler(OperationalError)
    async def handle_database_error(_request: Request, exc: OperationalError) -> JSONResponse:
        code = getattr(exc.orig, "sqlite_errorcode", None)
        if code is not None and (code & 0xFF) == sqlite3.SQLITE_BUSY:
            return JSONResponse(
                {"detail": "Database is busy; retry shortly"},
                status_code=503,
                headers={"Retry-After": "1"},
            )
        raise exc

    return app


app = create_app()
