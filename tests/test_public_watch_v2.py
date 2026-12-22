import json
from calendar import monthrange
from datetime import datetime
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from config.settings import settings
from config.watchRateLimit import limiter
from controllers import mosqueDirectoryController, watchTimetableController
from scraping import public_pages


@pytest.fixture
def client(monkeypatch, tmp_path):
    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromisoformat("2026-03-29T01:30:00+00:00").astimezone(tz)

    def page(name, zone, times):
        return {
            "name": name,
            "timezone": zone,
            "calendar": [{str(day): times for day in range(1, monthrange(2026, month)[1] + 1)}
                         for month in range(1, 13)],
        }

    def get_page(url, *, timeout):
        path = url.removeprefix("https://mawaqit.net/fr/")
        if path == "id/256":
            return SimpleNamespace(
                status_code=200,
                text='<link rel="canonical" href="https://mawaqit.net/fr/paris-test">',
            )
        if path == "m/paris-test":
            data = page("Paris", "Europe/Paris", ["06:05", "07:15", "13:45", "17:15", "20:20", "00:20"])
        elif path == "new-york-test":
            data = page("New York", "America/New_York", ["05:30", "06:45", "13:05", "16:30", "19:15", "20:30"])
        elif path == "unavailable-test":
            return SimpleNamespace(status_code=200, text="<title>No public timetable</title>")
        else:
            return SimpleNamespace(status_code=404, text="")
        return SimpleNamespace(status_code=200, text=f"<script>var confData = {json.dumps(data)};</script>")

    directory = tmp_path / "directory.json"
    directory.write_text('[{"mosque_id":"256","latitude":48.84,"longitude":2.35}]', encoding="utf-8")
    monkeypatch.setattr(settings, "MAWAQIT_DIRECTORY_PATH", directory)
    monkeypatch.setattr(public_pages, "redisClient", None)
    monkeypatch.setattr(public_pages.requests, "get", get_page)
    monkeypatch.setattr(watchTimetableController, "datetime", FrozenDateTime)

    app = FastAPI()
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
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
