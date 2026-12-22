import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException

import scraping.script as script


MOSQUE_SLUG = r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,127}"


def fetch_public_mawaqit(mosque_id: str):
    """Read any mosque, by numeric ID or URL name, with the same reader as v1."""
    if not re.fullmatch(MOSQUE_SLUG, mosque_id):
        raise HTTPException(status_code=422, detail="Invalid Mawaqit mosque identifier")
    if mosque_id.isdecimal():
        if len(mosque_id) > 12:
            raise HTTPException(status_code=422, detail="Invalid numeric Mawaqit mosque ID")
        mosque_id = f"id/{mosque_id}"

    try:
        return script.fetch_mawaqit(mosque_id)
    except HTTPException as error:
        # v1 answers 500 when a page has no timetable, v2 documents 502
        if error.status_code != 500:
            raise
        raise HTTPException(status_code=502, detail=error.detail) from error


def mosque_timezone(conf_data):
    name = conf_data.get("timezone")
    if not isinstance(name, str) or not name.strip():
        return None
    try:
        return ZoneInfo(name.strip())
    except (ValueError, ZoneInfoNotFoundError):
        return None
