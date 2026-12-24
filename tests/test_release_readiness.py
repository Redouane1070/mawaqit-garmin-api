import base64
import gzip
import json
import lzma
from types import SimpleNamespace

from fastapi.testclient import TestClient
from pydantic import TypeAdapter
from redis.exceptions import RedisError

from config.watchRateLimit import limiter
from controllers import watchController
from controllers.mosqueDirectoryController import DirectoryMosque, load_directory
from main import app
from scraping import script
from scripts.build_mosque_directory import convert_export, parse_mosque_page


def test_privacy_page_served():
    client = TestClient(app)
    response = client.get("/privacy")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    body = response.text
    assert "RA Tech" in body
    assert "contact@ratech.dev" in body
    assert "Garmin" in body
    assert "Turn off nearest mosque" in body


def test_legacy_watch_routes_include_rate_limit_headers(monkeypatch):
    def fake_fetch(mosque_id):
        months = [{} for _ in range(12)]
        months[11]["23"] = ["06:41", "08:41", "12:42", "14:25", "16:42", "18:42"]
        months[11]["24"] = ["06:42", "08:42", "12:43", "14:26", "16:43", "18:43"]
        return {"timezone": "Europe/Brussels", "calendar": months}

    from datetime import datetime
    from zoneinfo import ZoneInfo

    monkeypatch.setattr(watchController, "MOSQUE_ID", "alansar-leeuw")
    monkeypatch.setattr(script, "fetch_mawaqit", fake_fetch)
    monkeypatch.setattr(
        script,
        "_now_in_timezone",
        lambda tz: datetime(2026, 12, 23, 12, 0, tzinfo=ZoneInfo(tz)),
    )
    limiter.reset()
    client = TestClient(app)
    for route in ("/watch/today", "/watch/next"):
        response = client.get(route)
        assert response.status_code == 200
        assert "X-RateLimit-Limit" in response.headers
    limiter.reset()


def test_redis_write_error_does_not_break_fetch(monkeypatch):
    class BrokenRedis:
        def get(self, key):
            return None

        def set(self, key, value, ex=None):
            raise RedisError("read-only replica")

    def fake_get(url, timeout):
        return SimpleNamespace(
            status_code=200,
            text=(
                '<meta property="og:title" content="Test Mosque"/>'
                '<script>var latitude = 48.84; var longitude = 2.35;</script>'
                '<script id="screen-payload">AAAA</script>'
            ),
        )

    monkeypatch.setattr(script, "redisClient", BrokenRedis())
    monkeypatch.setattr(script.requests, "get", fake_get)
    monkeypatch.setattr(script, "_decode_with_key_refresh", lambda b64, html_text, mid: {"calendar": []})

    result = script.fetch_mawaqit("test-mosque")
    assert result["name"] == "Test Mosque"
    assert result["timezone"] == "Europe/Paris"


def test_directory_builder_parsers_match_schema():
    html = (
        '<link rel="canonical" href="https://mawaqit.net/fr/grande-mosquee-de-paris" />'
        '<script>var latitude = 48.842377464254; var longitude = 2.3548269608521;</script>'
        '<script id="screen-payload">abc</script>'
    )
    by_id = parse_mosque_page(html, 256, use_slug=False)
    by_slug = parse_mosque_page(html, 256, use_slug=True)
    assert by_id == {"mosque_id": "256", "latitude": 48.842377, "longitude": 2.354827}
    assert by_slug["mosque_id"] == "grande-mosquee-de-paris"
    assert parse_mosque_page("<html>no payload</html>", 256) is None
    assert parse_mosque_page('<script id="screen-payload">x</script>latitude = 0; longitude = 0;', 256) is None

    converted = convert_export([
        {"id": 256, "lat": 48.842377, "lon": 2.354827},
        {"slug": "alansar-leeuw", "latitude": 50.78849, "longitude": 4.27976},
        {"slug": "alansar-leeuw", "latitude": 50.78849, "longitude": 4.27976},
        {"slug": "../bad", "latitude": 50.0, "longitude": 4.0},
    ])
    validated = TypeAdapter(list[DirectoryMosque]).validate_json(json.dumps(converted))
    assert len(validated) == 2


def test_load_directory_supports_plain_gzip_and_base64(tmp_path):
    payload = json.dumps([
        {"mosque_id": "256", "latitude": 48.842377, "longitude": 2.354827},
        {"mosque_id": "alansar-leeuw", "latitude": 50.78849, "longitude": 4.27976},
    ]).encode("utf-8")
    plain = tmp_path / "dir.json"
    gz = tmp_path / "dir.json.gz"
    b64 = tmp_path / "dir.json.gz.b64"
    xz_b64 = tmp_path / "dir.json.xz.b64"
    compressed = gzip.compress(payload, compresslevel=9)
    xz_compressed = lzma.compress(payload, preset=9)
    plain.write_bytes(payload)
    gz.write_bytes(compressed)
    b64.write_bytes(base64.b64encode(compressed))
    xz_b64.write_bytes(base64.b64encode(xz_compressed))
    assert load_directory(plain) == load_directory(gz) == load_directory(b64) == load_directory(xz_b64)
