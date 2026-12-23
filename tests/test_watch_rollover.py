from datetime import date, datetime
from zoneinfo import ZoneInfo

from controllers import watchTimetableController


def test_december_31_includes_january_1_in_mosque_time(monkeypatch):
    class NewYearDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromisoformat("2026-12-31T22:30:00+00:00").astimezone(tz)

    calendar = [{} for _ in range(12)]
    calendar[11]["31"] = ["06:05", "07:15", "13:45", "17:15", "20:20", "00:20"]
    calendar[0]["1"] = ["06:10", "07:20", "13:45", "17:15", "20:20", "00:20"]
    monkeypatch.setattr(watchTimetableController, "datetime", NewYearDateTime)
    monkeypatch.setattr(
        watchTimetableController, "load_mosque",
        lambda mosque_id: ({"calendar": calendar}, "Paris", ZoneInfo("Europe/Paris")),
    )

    timetable = watchTimetableController.timetable_for_id("256")

    assert timetable.today.date == date(2026, 12, 31)
    tomorrow = timetable.tomorrow
    assert tomorrow is not None
    assert tomorrow.date == date(2027, 1, 1)
    assert timetable.today.ends_at_epoch == tomorrow.starts_at_epoch
    assert tomorrow.times["fajr"].epoch_seconds == int(
        datetime.fromisoformat("2027-01-01T06:10:00+01:00").timestamp()
    )
