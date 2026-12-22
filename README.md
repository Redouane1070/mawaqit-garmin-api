# Mawaqit Garmin API

[Garmin API fork](https://github.com/Redouane1070/mawaqit-garmin-api) of [mrsofiane/mawaqit-api](https://github.com/mrsofiane/mawaqit-api).

## Garmin watch timetable

`GET /watch/v2/today?mosque_id=256` and `GET /watch/v2/next?mosque_id=256` return the same JSON as `/watch/today` and `/watch/next`, for any mosque instead of only `MOSQUE_ID`. `mosque_id` is the numeric Mawaqit ID or the name at the end of the mosque page URL (`alansar-leeuw`). Free-text name search is not supported.

`GET /watch/v2/timetable?mosque_id=256` accepts a numeric Mawaqit ID or the slug from a mosque page. It returns the mosque name and time zone, each day's local midnight bounds, and prayer times as both local strings and Unix timestamps. An existing mosque that lacks a usable public timetable returns `502`. [Example mosque](https://mawaqit.net/en/grande-mosquee-de-paris)

`POST /watch/v2/timetable/nearest` accepts JSON containing `latitude` and `longitude` and returns the nearest timetable. Set `MAWAQIT_DIRECTORY_PATH` to a JSON array with `mosque_id`, `latitude`, and `longitude` for each entry. Configure a current directory for the region you serve. Automatic lookup returns `503` without a directory, or `404` if no entry is within `MAWAQIT_MAX_DISTANCE_KM` (50 km by default). [Mawaqit API policy](https://help.mawaqit.net/en/articles/11991838-can-i-use-your-api)

The v2 watch endpoints share a rate limit of `RATE_LIMIT` requests per client IP (`60/minute` by default). Clients receiving `429` can use `Retry-After`. Enable Redis to share rate-limit counters and timetable caching across workers. Configure the ASGI server to trust only your reverse proxy's forwarded client addresses. [Uvicorn proxy settings](https://www.uvicorn.org/settings/#http)

To run the service locally, install `requirements.txt`, then start it with `python -m uvicorn main:app` and open `/docs`.

[![GitHub Repo stars](https://img.shields.io/github/stars/mrsofiane/mawaqit-api?style=flat)](https://github.com/mrsofiane/mawaqit-api/stargazers)
![GitHub Tag](https://img.shields.io/github/v/tag/mrsofiane/mawaqit-api)
![GitHub License](https://img.shields.io/github/license/mrsofiane/mawaqit-api)
![GitHub Actions Workflow Status](https://img.shields.io/github/actions/workflow/status/mrsofiane/mawaqit-api/python-app.yml)
[![GitHub release](https://img.shields.io/github/release/mrsofiane/mawaqit-api.svg)](https://github.com/mrsofiane/mawaqit-api/releases)

Mawaqi Api is a Rest Api for [mawaqit.net](https://mawaqit.net) using FastApi framework,
the mawaqit.net website gives you the prayer times for more than 8000 mosques around the world,
the idea behind this api is to create an api web app that uses the mawaqit website as data source
to fetch prayer times and return them in json with the minimum information needed,
the current website is using php so it's returning the whole html every get request.

## Documentation

Find the installation and usage documentation [here](https://mrsofiane.me/mawaqit-api).

## License

[MIT](https://github.com/mrsofiane/mawaqit-api/blob/main/LICENSE.md)
