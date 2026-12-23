import re
from datetime import date as CalendarDate
from datetime import datetime, time, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel

import scraping.script as script
from config.watchRateLimit import watch_limit
from controllers import watchController as watch
from controllers.mosqueDirectoryController import Coordinates, nearest_mosque
from scraping.public_pages import MOSQUE_SLUG, fetch_public_mawaqit, mosque_timezone

router = APIRouter(prefix="/watch/v2", tags=["watch"])

PRAYERS = ("fajr", "sunrise", "dhuhr", "asr", "maghrib", "isha")
CLOCK_TIME = re.compile(r"([01]?[0-9]|2[0-4]):([0-5][0-9])")


class PrayerTime(BaseModel):
    time: str
    epoch_seconds: int


class PrayerDay(BaseModel):
    date: CalendarDate
    starts_at_epoch: int
    ends_at_epoch: int
    times: dict[str, PrayerTime]


class WatchTimetable(BaseModel):
    mosque_id: str
    mosque: str
    timezone: str
    today: PrayerDay
    tomorrow: Optional[PrayerDay]


def build_prayer_day(conf_data, day, zone):
    try:
        times = conf_data["calendar"][day.month - 1][str(day.day)]
        if not isinstance(times, list):
            raise ValueError("Invalid calendar entry")
        # If the mosque lists Imsak separately, its next time is Fajr (Sabah).
        if conf_data.get("displayingSabahImsak") is True and len(times) == 7:
            times = times[1:]
        if len(times) != len(PRAYERS):
            raise ValueError("Unexpected timetable format")

        prayers = {}
        previous_epoch = None
        for prayer, raw_time in zip(PRAYERS, times):
            match = CLOCK_TIME.fullmatch(raw_time)
            if match is None:
                raise ValueError("Invalid prayer time")
            hour, minute = map(int, match.groups())
            prayer_date = day
            if hour == 24:
                if prayer != "isha":
                    raise ValueError("Unexpected time after midnight")
                prayer_date += timedelta(days=1)
                hour = 0
            wall_time = datetime.combine(prayer_date, time(hour, minute), tzinfo=zone)
            if prayer == "isha" and previous_epoch is not None and wall_time.timestamp() < previous_epoch:
                if wall_time.timestamp() >= prayers["fajr"].epoch_seconds:
                    raise ValueError("Isha must be after Maghrib or before dawn")
                wall_time += timedelta(days=1)
            epoch = int(wall_time.timestamp())
            if datetime.fromtimestamp(epoch, zone) != wall_time or (previous_epoch is not None and epoch < previous_epoch):
                raise ValueError("Invalid prayer time order or offset")
            prayers[prayer] = PrayerTime(time=wall_time.strftime("%H:%M"), epoch_seconds=epoch)
            previous_epoch = epoch
        starts_at = datetime.combine(day, time.min, tzinfo=zone)
        ends_at = datetime.combine(day + timedelta(days=1), time.min, tzinfo=zone)
        return PrayerDay(
            date=day,
            starts_at_epoch=int(starts_at.timestamp()),
            ends_at_epoch=int(ends_at.timestamp()),
            times=prayers,
        )
    except (IndexError, KeyError, TypeError, ValueError) as error:
        raise HTTPException(status_code=502, detail="Mawaqit did not publish a usable timetable for this date") from error


def load_mosque(mosque_id: str):
    """Return the calendar, display name and time zone of a mosque."""
    conf_data = fetch_public_mawaqit(mosque_id)
    # The configured mosque keeps the same name and time zone as on /watch.
    if mosque_id == watch.MOSQUE_ID:
        return conf_data, watch.MOSQUE_NAME, ZoneInfo(watch.TIMEZONE)
    zone = mosque_timezone(conf_data)
    if zone is None:
        raise HTTPException(status_code=502, detail="Mawaqit did not publish the mosque time zone")
    return conf_data, conf_data.get("name") or mosque_id, zone


def timetable_for_id(mosque_id: str):
    conf_data, name, zone = load_mosque(mosque_id)
    today = datetime.now(zone).date()
    tomorrow = today + timedelta(days=1)
    current_day = build_prayer_day(conf_data, today, zone)
    next_day = None
    try:
        # The public calendar is indexed by month and day, including January 1.
        next_day = build_prayer_day(conf_data, tomorrow, zone)
    except HTTPException:
        # Today's usable timetable can still be displayed on its own.
        pass
    return WatchTimetable(
        mosque_id=mosque_id,
        mosque=name,
        timezone=zone.key,
        today=current_day,
        tomorrow=next_day,
    )


MOSQUE_ID_QUERY = Query(pattern=rf"^{MOSQUE_SLUG}$", max_length=128)


@router.get("/today", summary="Get today's prayer times of any mosque")
@watch_limit
def watch_today(request: Request, response: Response, mosque_id: str = MOSQUE_ID_QUERY):
    conf_data, name, zone = load_mosque(mosque_id)
    now = script._now_in_timezone(zone.key)
    return watch.today_response(conf_data, now, mosque_id, name, zone.key)


@router.get("/next", summary="Get the next prayer of any mosque")
@watch_limit
def watch_next(request: Request, response: Response, mosque_id: str = MOSQUE_ID_QUERY):
    conf_data, name, zone = load_mosque(mosque_id)
    now = script._now_in_timezone(zone.key)
    return watch.next_response(conf_data, now, mosque_id, name, zone.key)


@router.get("/timetable", response_model=WatchTimetable, summary="Get a mosque's dated watch timetable")
@watch_limit
def watch_timetable(request: Request, response: Response, mosque_id: str = MOSQUE_ID_QUERY):
    return timetable_for_id(mosque_id)


@router.post("/timetable/nearest", response_model=WatchTimetable, summary="Get the nearest mosque's timetable")
@watch_limit
def nearest_watch_timetable(request: Request, response: Response, origin: Coordinates):
    return timetable_for_id(nearest_mosque(origin).mosque_id)
