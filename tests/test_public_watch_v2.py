import base64
import json
from calendar import monthrange
from datetime import datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from config.settings import settings
from config.watchRateLimit import limiter
from controllers import mosqueDirectoryController, watchController, watchTimetableController
from scraping import script

KEY = b"k" * 32


def screen_page(name, data):
    iv = bytes(range(16))
    body = bytes(b ^ iv[i % 16] ^ KEY[i % 32] for i, b in enumerate(json.dumps(data).encode()))
    payload = base64.b64encode(iv + body).decode()
    return (f'<meta property="og:title" content="{name}"/>'
            f'<script type="application/octet-stream" id="screen-payload">{payload}</script>')


@pytest.fixture
def client(monkeypatch, tmp_path):
    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromisoformat("2026-03-29T01:30:00+00:00").astimezone(tz)

    def page(name, zone, times):
        return SimpleNamespace(status_code=200, text=screen_page(name, {
            "timezone": zone,
            "calendar": [{str(day): times for day in range(1, monthrange(2026, month)[1] + 1)}
                         for month in range(1, 13)],
        }))

    def get_page(url, *, timeout):
        path = url.removeprefix("https://mawaqit.net/fr/")
        if path == "id/256":
            return page("Paris", "Europe/Paris", ["06:05", "07:15", "13:45", "17:15", "20:20", "00:20"])
        if path in ("m/new-york-test", "m/alansar-leeuw"):
            return page("New York &amp; Co", "America/New_York", ["05:30", "06:45", "13:05", "16:30", "19:15", "20:30"])
        if path == "unavailable-test":
            return SimpleNamespace(status_code=200, text="<title>No public timetable</title>")
        return SimpleNamespace(status_code=404, text="")

    directory = tmp_path / "directory.json"
    directory.write_text('[{"mosque_id":"256","latitude":48.84,"longitude":2.35}]', encoding="utf-8")
    monkeypatch.setattr(settings, "MAWAQIT_DIRECTORY_PATH", directory)
    monkeypatch.setattr(script, "redisClient", None)
    monkeypatch.setattr(script, "_payload_key", KEY)
    monkeypatch.setattr(script.requests, "get", get_page)
    monkeypatch.setattr(script, "_now_in_timezone", lambda zone: FrozenDateTime.now(ZoneInfo(zone)))
    monkeypatch.setattr(watchController, "MOSQUE_ID", "alansar-leeuw")
    monkeypatch.setattr(watchController, "MOSQUE_NAME", "Al Ansar Leeuw")
    monkeypatch.setattr(watchController, "TIMEZONE", "Europe/Brussels")
    monkeypatch.setattr(watchTimetableController, "datetime", FrozenDateTime)

    app = FastAPI()
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(watchController.router)
    app.include_router(mosqueDirectoryController.router)
    app.include_router(watchTimetableController.router)
    limiter.reset()
    with TestClient(app) as test_client:
        yield test_client
    limiter.reset()


def test_manual_and_nearest_have_the_same_dated_timetable(client):
    manual = client.get("/watch/v2/timetable", params={"mosque_id": "256"})
    automatic = client.post("/watch/v2/timetable/nearest", json={"latitude": 48.84, "longitude": 2.35})
    assert manual.status_code == automatic.status_code == 200
    paris = manual.json()
    assert paris == automatic.json()
    assert paris["timezone"] == "Europe/Paris"
    assert paris["today"]["date"] == "2026-03-29"
    assert paris["today"]["ends_at_epoch"] - paris["today"]["starts_at_epoch"] == 23 * 60 * 60
    assert paris["today"]["ends_at_epoch"] == paris["tomorrow"]["starts_at_epoch"]
    assert paris["today"]["times"]["isha"]["epoch_seconds"] == paris["today"]["ends_at_epoch"] + 20 * 60

    new_york = client.get("/watch/v2/timetable", params={"mosque_id": "new-york-test"}).json()
    assert new_york["timezone"] == "America/New_York"
    assert new_york["today"]["date"] == "2026-03-28"


def test_no_fallback_to_a_wrong_mosque(client, monkeypatch):
    assert client.get("/watch/v2/timetable", params={"mosque_id": "../../unrelated"}).status_code == 422
    assert client.get("/watch/v2/timetable", params={"mosque_id": "unavailable-test"}).status_code == 502
    assert client.post("/watch/v2/nearest", json={"latitude": 0, "longitude": 0}).status_code == 404
    monkeypatch.setattr(settings, "MAWAQIT_DIRECTORY_PATH", None)
    assert client.post("/watch/v2/nearest", json={"latitude": 48.84, "longitude": 2.35}).status_code == 503


def test_watch_routes_share_the_limit(client):
    route = "/watch/v2/timetable"
    params = {"mosque_id": "256"}
    result = client.get(route, params=params)
    assert result.status_code == 200
    limit = int(result.headers["X-RateLimit-Limit"])
    for _ in range(limit - 1):
        assert client.get(route, params=params).status_code == 200
    blocked = client.post("/watch/v2/nearest", json={"latitude": 48.84, "longitude": 2.35})
    assert blocked.status_code == 429
    assert blocked.headers["Retry-After"]


@pytest.mark.parametrize("endpoint", ["today", "next"])
def test_v2_matches_v1_for_the_configured_mosque(client, endpoint):
    v1 = client.get(f"/watch/{endpoint}")
    v2 = client.get(f"/watch/v2/{endpoint}", params={"mosque_id": "alansar-leeuw"})
    assert v1.status_code == v2.status_code == 200
    assert v1.json() == v2.json()


def test_v2_serves_any_mosque_by_id_or_name(client):
    paris = client.get("/watch/v2/today", params={"mosque_id": "256"}).json()
    assert (paris["mosque"], paris["timezone"], paris["fajr"]) == ("Paris", "Europe/Paris", "06:05")

    new_york = client.get("/watch/v2/next", params={"mosque_id": "new-york-test"}).json()
    assert (new_york["mosque"], new_york["timezone"]) == ("New York & Co", "America/New_York")
    assert (new_york["nextPrayer"], new_york["nextPrayerTime"]) == ("Fajr", "05:30")  # 21:30 there, after Isha

    assert client.get("/watch/v2/today", params={"mosque_id": "nope"}).status_code == 404
    assert client.get("/watch/v2/today", params={"mosque_id": "../x"}).status_code == 422
