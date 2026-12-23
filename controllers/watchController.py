from fastapi import APIRouter, Request, Response
from datetime import timedelta, timezone
import os

from config.watchRateLimit import watch_limit
import scraping.script as script

router = APIRouter(prefix="/watch", tags=["watch"])

MOSQUE_ID = os.getenv("MOSQUE_ID", "alansar-leeuw")
MOSQUE_NAME = os.getenv("MOSQUE_NAME", "Al Ansar Leeuw")
TIMEZONE = os.getenv("TIMEZONE", "Europe/Brussels")

PRAYER_ORDER = [
    ("fajr", "Fajr"),
    ("dhuhr", "Dhuhr"),
    ("asr", "Asr"),
    ("maghrib", "Maghrib"),
    ("isha", "Isha"),
]


def normalize_time(value):
    if value is None:
        return None

    value = str(value).strip()

    if len(value) >= 5:
        return value[:5]

    return value


def minutes_from_hhmm(value):
    hour, minute = value.split(":")
    return int(hour) * 60 + int(minute)


def today_response(conf_data, now, mosque_id, mosque_name, timezone_name):
    raw = script._calendar_day(conf_data, now, mosque_id)
    return {
        "date": now.strftime("%Y-%m-%d"),
        "timezone": timezone_name,
        "mosque": mosque_name,
        "fajr": normalize_time(raw["fajr"]),
        "chourouq": normalize_time(raw["sunrise"]),
        "dhuhr": normalize_time(raw["dohr"]),
        "asr": normalize_time(raw["asr"]),
        "maghrib": normalize_time(raw["maghreb"]),
        "isha": normalize_time(raw["icha"]),
    }


@router.get("/today")
@watch_limit
def watch_today(request: Request, response: Response):
    conf_data = script.fetch_mawaqit(MOSQUE_ID)
    now = script._now_in_timezone(TIMEZONE)
    return today_response(conf_data, now, MOSQUE_ID, MOSQUE_NAME, TIMEZONE)


@router.get("/next")
@watch_limit
def watch_next(request: Request, response: Response):
    conf_data = script.fetch_mawaqit(MOSQUE_ID)
    now = script._now_in_timezone(TIMEZONE)
    return next_response(conf_data, now, MOSQUE_ID, MOSQUE_NAME, TIMEZONE)


def next_response(conf_data, now, mosque_id, mosque_name, timezone_name):
    today = today_response(conf_data, now, mosque_id, mosque_name, timezone_name)
    now_minutes = now.hour * 60 + now.minute

    times = {
        "fajr": today["fajr"],
        "dhuhr": today["dhuhr"],
        "asr": today["asr"],
        "maghrib": today["maghrib"],
        "isha": today["isha"],
    }

    for key, label in PRAYER_ORDER:
        prayer_time = times.get(key)

        if not prayer_time:
            continue

        prayer_minutes = minutes_from_hhmm(prayer_time)

        if prayer_minutes >= now_minutes:
            return {
                "date": today["date"],
                "timezone": today["timezone"],
                "mosque": today["mosque"],
                "nextPrayer": label,
                "nextPrayerTime": prayer_time,
                "remainingMinutes": prayer_minutes - now_minutes,
                "times": times,
            }

    tomorrow = now + timedelta(days=1)
    fajr = normalize_time(script._calendar_day(conf_data, tomorrow, mosque_id)["fajr"])
    hours, minutes = divmod(minutes_from_hhmm(fajr), 60)
    fajr_datetime = tomorrow.replace(hour=hours, minute=minutes, second=0, microsecond=0)
    current_minute = now.replace(second=0, microsecond=0)
    remaining = fajr_datetime.astimezone(timezone.utc) - current_minute.astimezone(timezone.utc)
    remaining_minutes = int(remaining.total_seconds() // 60)
    return {
        "date": today["date"],
        "timezone": today["timezone"],
        "mosque": today["mosque"],
        "nextPrayer": "Fajr",
        "nextPrayerTime": fajr,
        "remainingMinutes": remaining_minutes,
        "tomorrow": True,
        "times": times,
    }
