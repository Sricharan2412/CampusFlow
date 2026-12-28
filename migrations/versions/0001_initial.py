"""Create profiles, events, saved events, and registrations."""

import sqlalchemy as sa
from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "profiles",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("role", sa.String(10), nullable=False),
        sa.CheckConstraint("role IN ('student', 'organizer')", name="ck_profile_role"),
    )
    op.create_table(
        "events",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("organizer_id", sa.String(32), sa.ForeignKey("profiles.id"), nullable=False),
        sa.Column("title", sa.String(150), nullable=False),
        sa.Column("description", sa.String(2000), nullable=False),
        sa.Column("category", sa.String(20), nullable=False),
        sa.Column("venue", sa.String(120), nullable=False),
        sa.Column("starts_at", sa.DateTime, nullable=False),
        sa.Column("ends_at", sa.DateTime, nullable=False),
        sa.Column("capacity", sa.Integer, nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.CheckConstraint("status IN ('draft', 'published', 'cancelled')", name="ck_event_status"),
        sa.CheckConstraint("capacity > 0", name="ck_event_capacity"),
        sa.CheckConstraint("ends_at > starts_at", name="ck_event_schedule"),
    )
    op.create_index("ix_events_organizer_id", "events", ["organizer_id"])
    op.create_index("ix_events_status_starts_at", "events", ["status", "starts_at"])
    op.create_table(
        "saved_events",
        sa.Column("student_id", sa.String(32), sa.ForeignKey("profiles.id"), primary_key=True),
        sa.Column("event_id", sa.Integer, sa.ForeignKey("events.id"), primary_key=True),
        sa.Column("saved_at", sa.DateTime, nullable=False),
    )
    op.create_table(
        "registrations",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("event_id", sa.Integer, sa.ForeignKey("events.id"), nullable=False),
        sa.Column("student_id", sa.String(32), sa.ForeignKey("profiles.id"), nullable=False),
        sa.Column("registered_at", sa.DateTime, nullable=False),
        sa.Column("cancelled_at", sa.DateTime),
    )
    op.create_index("ix_registrations_event_id", "registrations", ["event_id"])
    op.create_index("ix_registrations_student_id", "registrations", ["student_id"])
    op.create_index(
        "uq_registration_active", "registrations", ["event_id", "student_id"],
        unique=True, sqlite_where=sa.text("cancelled_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_table("registrations")
    op.drop_table("saved_events")
    op.drop_table("events")
    op.drop_table("profiles")
