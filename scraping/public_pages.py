import requests
from bs4 import BeautifulSoup
from datetime import datetime, time, timedelta, timezone
from fastapi import HTTPException
from config.redisClient import redisClient
from redis.exceptions import RedisError

import json
import re
from urllib.parse import urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


MOSQUE_SLUG = r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,127}"
CONF_DATA = re.compile(r"(?:var|let)\s+confData\s*=\s*(?=\{)")


def fetch_public_mawaqit(masjid_id: str):
    if not re.fullmatch(rf"(?:{MOSQUE_SLUG}|id/[0-9]{{1,12}})", masjid_id):
        raise HTTPException(status_code=422, detail="Invalid Mawaqit mosque identifier")

    cache_key = f"mawaqit:mosque:page:v2:{masjid_id}"
    if redisClient is not None:
        try:
            retrieved_data = redisClient.get(cache_key)
            if retrieved_data:
                cached = json.loads(retrieved_data)
                if isinstance(cached, dict):
                    return cached
        except (RedisError, ValueError):
            pass

    page = get_mosque_page(masjid_id)
    conf_data = read_conf_data(page)
    if conf_data is None:
        # Some mosque profiles link to a separate public timetable display.
        slug = canonical_mosque_slug(page) if masjid_id.startswith("id/") else masjid_id
        if slug is not None:
            try:
                conf_data = read_conf_data(get_mosque_page(f"m/{slug}"))
            except HTTPException as error:
                if error.status_code != 404:
                    raise
        if conf_data is None:
            raise HTTPException(status_code=502, detail="Mawaqit page did not contain a timetable")

    if redisClient is not None:
        try:
            redisClient.set(cache_key, json.dumps(conf_data), ex=page_cache_seconds(conf_data))
        except RedisError:
            pass
    return conf_data


def get_mosque_page(path):
    try:
        response = requests.get(f"https://mawaqit.net/fr/{path}", timeout=(3, 8))
    except requests.RequestException as error:
        raise HTTPException(status_code=502, detail="Could not reach Mawaqit") from error
    if response.status_code == 404:
        raise HTTPException(status_code=404, detail="Mosque not found")
    if response.status_code != 200:
        raise HTTPException(status_code=502, detail="Mawaqit timetable is unavailable")

    return BeautifulSoup(response.text, "html.parser")


def read_conf_data(page):
    page_script = page.find("script", string=CONF_DATA)
    if page_script is None:
        return None
    try:
        conf_data, _ = json.JSONDecoder().raw_decode(page_script.string, CONF_DATA.search(page_script.string).end())
    except ValueError as error:
        raise HTTPException(status_code=502, detail="Mawaqit returned an unreadable timetable") from error
    return conf_data


def canonical_mosque_slug(page):
    canonical = page.find("link", rel="canonical", href=True)
    if canonical is None:
        return None
    url = urlparse(canonical["href"])
    if url.scheme != "https" or url.netloc != "mawaqit.net":
        return None
    match = re.fullmatch(rf"/fr/(?:m/)?({MOSQUE_SLUG})/?", url.path)
    return match[1] if match else None


def mosque_timezone(conf_data):
    name = conf_data.get("timezone")
    if not isinstance(name, str) or not name.strip():
        return None
    try:
        return ZoneInfo(name.strip())
    except (ValueError, ZoneInfoNotFoundError):
        return None


def page_cache_seconds(conf_data):
    zone = mosque_timezone(conf_data) or timezone.utc
    now = datetime.now(zone)
    midnight = datetime.combine(now.date() + timedelta(days=1), time.min, tzinfo=zone)
    seconds_left = int(midnight.timestamp() - now.timestamp())
    return max(1, min(6 * 60 * 60, seconds_left))
