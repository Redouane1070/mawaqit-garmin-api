from fastapi import APIRouter, HTTPException
from datetime import datetime
from zoneinfo import ZoneInfo
from datetime import timedelta
import os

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


def today_brussels_date():
    return datetime.now(ZoneInfo(TIMEZONE)).strftime("%Y-%m-%d")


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


@router.get("/today")
def watch_today():
    try:
        raw = script.get_prayer_times_of_the_day(MOSQUE_ID)

        return {
            "date": today_brussels_date(),
            "timezone": TIMEZONE,
            "mosque": MOSQUE_NAME,
            "fajr": normalize_time(getattr(raw, "fajr", None) or raw.get("fajr")),
            "chourouq": normalize_time(getattr(raw, "sunrise", None) or raw.get("sunrise")),
            "dhuhr": normalize_time(getattr(raw, "dohr", None) or raw.get("dohr")),
            "asr": normalize_time(getattr(raw, "asr", None) or raw.get("asr")),
            "maghrib": normalize_time(getattr(raw, "maghreb", None) or raw.get("maghreb")),
            "isha": normalize_time(getattr(raw, "icha", None) or raw.get("icha")),
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not fetch prayer times: {str(error)}"
        )


@router.get("/next")
def watch_next():
    today = watch_today()

    now = datetime.now(ZoneInfo(TIMEZONE))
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

    # After Isha, show tomorrow's Fajr placeholder for V1.
    return {
        "date": today["date"],
        "timezone": today["timezone"],
        "mosque": today["mosque"],
        "nextPrayer": "Fajr",
        "nextPrayerTime": today["fajr"],
        "remainingMinutes": None,
        "tomorrow": True,
        "times": times,
    }