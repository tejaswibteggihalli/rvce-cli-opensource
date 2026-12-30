"""Show the current and next class from a weekly timetable."""

import csv
import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import typer

from rvce_cli.commands.timetable import ClassSession, read_timetable
from rvce_cli.core.formatting import fail

app = typer.Typer()
IST = ZoneInfo("Asia/Kolkata")


@dataclass(frozen=True)
class ClassStatus:
    """The schedule state for one point in time."""

    current: ClassSession | None
    next_class: ClassSession | None
    minutes_remaining: int | None
    has_classes_today: bool


def get_class_status(classes: list[ClassSession], as_of: datetime) -> ClassStatus:
    """Find classes for `as_of`; naive datetimes are IST, aware ones are converted."""
    if as_of.tzinfo is not None:
        as_of = as_of.astimezone(IST)
    current_time = as_of.time().replace(tzinfo=None)
    today = sorted(
        (session for session in classes if session.weekday == as_of.weekday()),
        key=lambda session: session.start,
    )
    current = next(
        (session for session in today if session.start <= current_time < session.end),
        None,
    )
    if current:
        upcoming = next(
            (session for session in today if session.start >= current.end), None
        )
    else:
        upcoming = next(
            (session for session in today if session.start > current_time), None
        )
    minutes_remaining = None
    if current:
        end = datetime.combine(as_of.date(), current.end)
        minutes_remaining = math.ceil(
            (end - as_of.replace(tzinfo=None)).total_seconds() / 60
        )

    return ClassStatus(current, upcoming, minutes_remaining, bool(today))


@app.command()
def now(file: Path = typer.Option(..., "--file", help="CSV timetable file.")) -> None:
    """Show the class in progress and the next class today."""
    try:
        status = get_class_status(read_timetable(file), datetime.now(IST))
    except (OSError, UnicodeError, csv.Error, ValueError) as error:
        fail(str(error))

    if not status.has_classes_today:
        typer.echo("No classes today.")
        return

    if status.current:
        typer.echo(
            f"Now: {status.current.subject}, room {status.current.room} "
            f"(ends in {status.minutes_remaining} min)"
        )
    else:
        typer.echo("Now: No class currently.")

    if status.next_class:
        typer.echo(
            f"Next: {status.next_class.subject}, room {status.next_class.room} "
            f"at {status.next_class.start:%H:%M}"
        )
    else:
        typer.echo("Next: No more classes today.")
