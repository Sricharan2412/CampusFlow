from datetime import datetime
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import APIKeyHeader
from sqlalchemy import text
from sqlalchemy.orm import Session

from .clock import campus_now
from .models import Profile

demo_header = APIKeyHeader(
    name="X-Demo-User", auto_error=False,
    description="Local demo profile ID, not a credential. Never use as production authentication.",
)


def get_session(request: Request):
    with Session(request.app.state.engine, expire_on_commit=False) as session:
        yield session


def begin_write(session: Session) -> None:
    # Reserve SQLite's single writer slot before reading state this request will change.
    session.execute(text("BEGIN IMMEDIATE"))


def get_profile(
    request: Request,
    profile_id: Annotated[str | None, Depends(demo_header)],
) -> Profile:
    if not request.app.state.demo_identity:
        raise HTTPException(403, "Demo identity is disabled")
    if not profile_id:
        raise HTTPException(401, "Supply X-Demo-User", headers={"WWW-Authenticate": "APIKey"})
    # Keep identity reads outside the request's write transaction.
    with Session(request.app.state.engine) as session:
        profile = session.get(Profile, profile_id)
        if profile is None:
            raise HTTPException(401, "Unknown demo profile", headers={"WWW-Authenticate": "APIKey"})
        return profile


def require_student(profile: Annotated[Profile, Depends(get_profile)]) -> Profile:
    if profile.role != "student":
        raise HTTPException(403, "Student role required")
    return profile


def require_organizer(profile: Annotated[Profile, Depends(get_profile)]) -> Profile:
    if profile.role != "organizer":
        raise HTTPException(403, "Organizer role required")
    return profile


Db = Annotated[Session, Depends(get_session)]
Student = Annotated[Profile, Depends(require_student)]
Organizer = Annotated[Profile, Depends(require_organizer)]
Now = Annotated[datetime, Depends(campus_now)]
