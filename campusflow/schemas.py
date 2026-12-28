from datetime import datetime
from typing import Annotated, Self

from pydantic import (
    AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, model_validator,
)

from .clock import to_campus_time
from .models import Category, Role, Status

Title = Annotated[str, StringConstraints(min_length=3, max_length=150)]
Description = Annotated[str, StringConstraints(min_length=1, max_length=2000)]
Venue = Annotated[str, StringConstraints(min_length=2, max_length=120)]
Capacity = Annotated[int, Field(ge=1, le=5000)]
# Clients must send an explicit offset (e.g. +05:30 or Z); values are stored as IST.
CampusTime = Annotated[AwareDatetime, AfterValidator(to_campus_time)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class EventCreate(Input):
    title: Title
    description: Description
    category: Category
    venue: Venue
    starts_at: CampusTime
    ends_at: CampusTime
    capacity: Capacity


class EventUpdate(Input):
    title: Title | None = None
    description: Description | None = None
    category: Category | None = None
    venue: Venue | None = None
    starts_at: CampusTime | None = None
    ends_at: CampusTime | None = None
    capacity: Capacity | None = None

    @model_validator(mode="after")
    def require_changes(self) -> Self:
        if not self.model_fields_set or any(
            getattr(self, field) is None for field in self.model_fields_set
        ):
            raise ValueError("Provide at least one field; null values are not allowed")
        return self


class ProfileView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    role: Role


class EventView(BaseModel):
    id: int
    organizer_id: str
    title: str
    description: str
    category: Category
    venue: str
    starts_at: datetime
    ends_at: datetime
    capacity: int
    status: Status
    registered_count: int
    seats_left: int


class RegistrationView(BaseModel):
    id: int
    event_id: int
    event_title: str
    event_status: Status
    event_starts_at: datetime
    registered_at: datetime
    cancelled_at: datetime | None


class Participant(BaseModel):
    registration_id: int
    student_id: str
    name: str
    registered_at: datetime


class ParticipantList(BaseModel):
    event_id: int
    capacity: int
    registered_count: int
    seats_left: int
    cancelled_count: int
    participants: list[Participant]
