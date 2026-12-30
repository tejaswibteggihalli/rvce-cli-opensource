from datetime import datetime, time, timezone

import pytest
from typer.testing import CliRunner

from rvce_cli.commands import now as now_command
from rvce_cli.commands.now import get_class_status
from rvce_cli.commands.timetable import ClassSession
from rvce_cli.main import app


def _session(weekday, start, end, subject):
    return ClassSession(
        weekday, time.fromisoformat(start), time.fromisoformat(end), subject, "A101"
    )


@pytest.mark.parametrize(
    ("sessions", "as_of", "current", "next_class", "minutes", "has_classes"),
    [
        (
            [(0, "09:00", "10:00", "DBMS"), (0, "11:00", "12:00", "Maths")],
            datetime(2027, 1, 4, 9, 40),
            "DBMS",
            "Maths",
            20,
            True,
        ),
        (
            [(0, "09:00", "10:00", "DBMS"), (0, "11:00", "12:00", "Maths")],
            datetime(2027, 1, 4, 8, 30),
            None,
            "DBMS",
            None,
            True,
        ),
        (
            [(0, "09:00", "10:00", "DBMS"), (0, "10:00", "11:00", "Maths")],
            datetime(2027, 1, 4, 10, 0),
            "Maths",
            None,
            60,
            True,
        ),
        (
            [(0, "09:00", "10:00", "DBMS")],
            datetime(2027, 1, 4, 10, 0),
            None,
            None,
            None,
            True,
        ),
        (
            [(0, "10:00", "11:00", "Maths"), (0, "09:00", "10:00", "DBMS")],
            datetime(2027, 1, 4, 9, 40),
            "DBMS",
            "Maths",
            20,
            True,
        ),
        (
            [(0, "09:00", "10:00", "DBMS")],
            datetime(2027, 1, 4, 9, 59, 30),
            "DBMS",
            None,
            1,
            True,
        ),
        (
            [(0, "09:00", "10:00", "DBMS"), (0, "11:00", "12:00", "Maths")],
            datetime(2027, 1, 4, 10, 30),
            None,
            "Maths",
            None,
            True,
        ),
        (
            [(0, "09:00", "10:00", "DBMS")],
            datetime(2027, 1, 4, 10, 30),
            None,
            None,
            None,
            True,
        ),
        (
            [(1, "09:00", "10:00", "DBMS")],
            datetime(2027, 1, 4, 10, 30),
            None,
            None,
            None,
            False,
        ),
        (
            [(0, "01:00", "02:00", "DBMS")],
            datetime(2027, 1, 3, 20, 10, tzinfo=timezone.utc),
            "DBMS",
            None,
            20,
            True,
        ),
    ],
    ids=[
        "during-class",
        "before-first-class",
        "class-boundary",
        "class-end",
        "unsorted-classes",
        "minute-rounding",
        "between-classes",
        "after-last-class",
        "day-off",
        "timezone-day-rollover",
    ],
)
def test_get_class_status(sessions, as_of, current, next_class, minutes, has_classes):
    """Find current/upcoming classes across schedule and timezone boundaries."""
    classes = [_session(*session) for session in sessions]

    status = get_class_status(classes, as_of)

    assert (status.current.subject if status.current else None) == current
    assert (status.next_class.subject if status.next_class else None) == next_class
    assert status.minutes_remaining == minutes
    assert status.has_classes_today is has_classes


@pytest.mark.parametrize(
    ("rows", "clock", "expected"),
    [
        (
            "Mon,09:00,10:00,DBMS,A101\nMon,11:00,12:00,Maths,A102\n",
            (2027, 1, 4, 9, 40),
            (
                "Now: DBMS, room A101 (ends in 20 min)",
                "Next: Maths, room A102 at 11:00",
            ),
        ),
        (
            "Mon,09:00,10:00,DBMS,A101\nMon,11:00,12:00,Maths,A102\n",
            (2027, 1, 4, 10, 30),
            ("Now: No class currently.", "Next: Maths, room A102 at 11:00"),
        ),
        (
            "Mon,09:00,10:00,DBMS,A101\n",
            (2027, 1, 4, 10, 30),
            ("Now: No class currently.", "Next: No more classes today."),
        ),
        (
            "Tue,09:00,10:00,DBMS,A101\n",
            (2027, 1, 4, 9, 40),
            ("No classes today.",),
        ),
    ],
    ids=["during-class", "between-classes", "after-last-class", "day-off"],
)
def test_now_command_displays_schedule_state(
    tmp_path, monkeypatch, rows, clock, expected
):
    csv_path = tmp_path / "classes.csv"
    csv_path.write_text("day,start,end,subject,room\n" + rows, encoding="utf-8")
    real_datetime = datetime

    class FixedDateTime(real_datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(*clock, tzinfo=tz)

    monkeypatch.setattr(now_command, "datetime", FixedDateTime)
    result = CliRunner().invoke(app, ["now", "--file", str(csv_path)])

    assert result.exit_code == 0
    for line in expected:
        assert line in result.output


@pytest.mark.parametrize(
    ("contents", "message"),
    [
        (None, "No such file or directory"),
        ("day,start,end,subject,room\nMon,9:3,10:00,DBMS,A101\n", "CSV row 2"),
    ],
    ids=["missing-file", "bad-row"],
)
def test_now_command_reports_input_errors(tmp_path, contents, message):
    csv_path = tmp_path / "classes.csv"
    if contents is not None:
        csv_path.write_text(contents, encoding="utf-8")

    result = CliRunner().invoke(app, ["now", "--file", str(csv_path)])

    assert result.exit_code == 1
    assert message in result.output
    assert "Traceback" not in result.output
