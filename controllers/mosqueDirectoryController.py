import base64
import gzip
import lzma
from functools import lru_cache
from math import asin, cos, radians, sin, sqrt
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field, TypeAdapter

from config.settings import settings
from config.watchRateLimit import watch_limit
from scraping.public_pages import MOSQUE_SLUG

router = APIRouter(prefix="/watch/v2", tags=["watch"])


class Coordinates(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class DirectoryMosque(Coordinates):
    mosque_id: str = Field(pattern=rf"^{MOSQUE_SLUG}$", max_length=128)


class NearestMosque(BaseModel):
    mosque_id: str
    distance_km: float


@lru_cache(maxsize=1)
def load_directory(path: Path) -> list[DirectoryMosque]:
    raw = path.read_bytes()
    if path.suffix == ".b64":
        raw = base64.b64decode(raw.strip())
    if path.suffix == ".xz" or raw[:6] == b"\xfd7zXZ\x00":
        raw = lzma.decompress(raw)
    elif path.suffix == ".gz" or raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    directory = TypeAdapter(list[DirectoryMosque]).validate_json(raw)
    if not directory or len({mosque.mosque_id for mosque in directory}) != len(directory):
        raise ValueError("The mosque directory must contain unique mosque IDs")
    if any(mosque.mosque_id.isdecimal() and len(mosque.mosque_id) > 12 for mosque in directory):
        raise ValueError("The mosque directory contains an invalid numeric ID")
    return directory


def distance_km(origin: Coordinates, mosque: Coordinates) -> float:
    latitude = radians(origin.latitude)
    mosque_latitude = radians(mosque.latitude)
    longitude_delta = radians(mosque.longitude - origin.longitude)
    haversine = (
        sin((mosque_latitude - latitude) / 2) ** 2
        + cos(latitude) * cos(mosque_latitude) * sin(longitude_delta / 2) ** 2
    )
    return 6371.0 * 2 * asin(sqrt(min(1.0, haversine)))


def nearest_mosque(origin: Coordinates):
    path = settings.MAWAQIT_DIRECTORY_PATH
    if path is None:
        raise HTTPException(status_code=503, detail="A mosque directory is not configured")
    try:
        directory = load_directory(path)
    except (OSError, ValueError) as error:
        raise HTTPException(status_code=503, detail="The mosque directory is unavailable") from error

    distance, mosque_id = min((distance_km(origin, mosque), mosque.mosque_id) for mosque in directory)
    if distance > settings.MAWAQIT_MAX_DISTANCE_KM:
        raise HTTPException(status_code=404, detail="No mosque in the configured directory is close enough")
    return NearestMosque(mosque_id=mosque_id, distance_km=round(distance, 1))


@router.post("/nearest", response_model=NearestMosque, summary="Find a mosque near these coordinates")
@watch_limit
def watch_nearest(request: Request, response: Response, origin: Coordinates):
    return nearest_mosque(origin)
