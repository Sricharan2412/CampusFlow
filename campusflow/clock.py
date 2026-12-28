from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30), "IST")


def campus_now() -> datetime:
    """Current Vellore wall-clock time, without tzinfo, matching stored datetimes."""
    return datetime.now(IST).replace(tzinfo=None, microsecond=0)


def to_campus_time(value: datetime) -> datetime:
    try:
        return value.astimezone(IST).replace(tzinfo=None)
    except OverflowError as exc:
        raise ValueError("datetime is out of range") from exc


def from_campus_time(value: datetime) -> datetime:
    return value.replace(tzinfo=IST)
