from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from main import app
from controllers import watchController as watch
from scraping import script

client = TestClient(app)


@pytest.fixture
def calendar(monkeypatch):
    def data(mosque_id):
        assert mosque_id == 'alansar-leeuw'
        return {
            'timezone': 'Europe/Brussels',
            'calendar': months,
            'times': ['01:00'] * 5,
        }

    months = [{} for _ in range(12)]
    months[11]['31'] = ['07:00', '08:30', '12:00', '14:00', '17:00', '19:00']
    months[0]['1'] = ['07:05', '08:31', '12:01', '14:01', '17:01', '19:01']
    monkeypatch.setattr(watch, 'MOSQUE_ID', 'alansar-leeuw')
    monkeypatch.setattr(watch, 'MOSQUE_NAME', 'Al Ansar Leeuw')
    monkeypatch.setattr(watch, 'TIMEZONE', 'Europe/Brussels')
    monkeypatch.setattr(script, 'fetch_mawaqit', data)
    return months


def set_now(monkeypatch, year, month, day, hour, minute):
    monkeypatch.setattr(script, '_now_in_timezone', lambda tz: datetime(year, month, day, hour, minute, tzinfo=ZoneInfo(tz)))


def test_watch_today(monkeypatch, calendar):
    set_now(monkeypatch, 2026, 12, 31, 13, 30)
    response = client.get('/watch/today')
    assert response.status_code == 200
    assert response.json() == {
        'date': '2026-12-31', 'timezone': 'Europe/Brussels', 'mosque': 'Al Ansar Leeuw',
        'fajr': '07:00', 'chourouq': '08:30', 'dhuhr': '12:00', 'asr': '14:00',
        'maghrib': '17:00', 'isha': '19:00',
    }


@pytest.mark.parametrize('hour, minute, prayer, prayer_time, remaining', [
    (7, 0, 'Fajr', '07:00', 0), (7, 1, 'Dhuhr', '12:00', 299),
    (13, 30, 'Asr', '14:00', 30), (19, 0, 'Isha', '19:00', 0),
    (19, 1, 'Fajr', '07:05', 724),
])
def test_watch_next(monkeypatch, calendar, hour, minute, prayer, prayer_time, remaining):
    set_now(monkeypatch, 2026, 12, 31, hour, minute)
    response = client.get('/watch/next')
    assert response.status_code == 200
    data = response.json()
    assert data['nextPrayer'] == prayer
    assert data['nextPrayerTime'] == prayer_time
    assert data['remainingMinutes'] == remaining
    assert data.get('tomorrow', False) == (hour == 19 and minute == 1)
    assert data['times']['fajr'] == '07:00'


def test_watch_new_year(monkeypatch, calendar):
    set_now(monkeypatch, 2027, 1, 1, 0, 0)
    response = client.get('/watch/today')
    assert response.status_code == 200
    assert response.json()['date'] == '2027-01-01'
    assert response.json()['fajr'] == '07:05'


@pytest.mark.parametrize('endpoint', ['/watch/today', '/watch/next'])
def test_watch_preserves_upstream_error(monkeypatch, endpoint):
    def unavailable(mosque_id):
        raise HTTPException(502, 'Upstream unavailable')

    monkeypatch.setattr(script, 'fetch_mawaqit', unavailable)
    response = client.get(endpoint)
    assert response.status_code == 502
    assert response.json() == {'detail': 'Upstream unavailable'}


def test_health():
    response = client.get('/health')
    assert response.status_code == 200
    assert response.json() == {'ok': True}
