from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from config.watchRateLimit import limiter
from controllers import mawaqitController
from controllers import mosqueDirectoryController
from controllers import watchController
from controllers import watchTimetableController

app = FastAPI()
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.include_router(mawaqitController.router)
app.include_router(watchController.router)
app.include_router(mosqueDirectoryController.router)
app.include_router(watchTimetableController.router)

PRIVACY_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Mawaqit Face Privacy Policy — RA Tech</title>
  <style>
    body { font-family: system-ui, -apple-system, sans-serif; line-height: 1.6; max-width: 720px; margin: 2rem auto; padding: 0 1.25rem; color: #1a1a1a; }
    h1, h2 { line-height: 1.25; }
    .meta { color: #555; font-size: 0.95rem; }
  </style>
</head>
<body>
  <h1>Mawaqit Face Privacy Policy</h1>
  <p class="meta">Operator: RA Tech &middot; Contact: <a href="mailto:contact@ratech.dev">contact@ratech.dev</a> &middot; Last updated: December 23, 2026</p>

  <p>Mawaqit Face is a free Garmin Connect IQ watch face operated by RA Tech. This policy explains what data is processed when the watch face communicates with the prayer timetable server at <code>prayer.ratech.dev</code>.</p>

  <h2>Mosque Selection &amp; Timetable Requests</h2>
  <p>When you configure a mosque ID or slug, the watch sends that identifier to the prayer server to fetch today's and tomorrow's prayer timetable. The watch stores the selected mosque and timetable locally for offline display.</p>

  <h2>Optional Nearest-Mosque Location Lookup</h2>
  <p>Nearest-mosque lookup is strictly optional and disabled by default. Only after you tap <strong>Use nearest mosque</strong> in the watch's <strong>Customize</strong> menu and confirm the prompt may the watch send the latitude and longitude of a recent Garmin GPS fix (taken within the past 30 minutes) to <code>POST /watch/v2/timetable/nearest</code>.</p>
  <p>The server uses those coordinates solely in memory to select the closest mosque from its configured directory and return that mosque's timetable. Coordinates are not tied to an account, user profile, or advertising identifier, and are not intentionally persisted by the application.</p>

  <h2>Withdrawing Consent &amp; Manual Mode</h2>
  <p>In the watch face's <strong>Customize</strong> menu, select <strong>Turn off nearest mosque</strong> to revoke location consent and clear the automatic selection. You can enter a mosque ID or slug manually at any time to fetch timetables without sharing GPS coordinates.</p>

  <h2>Infrastructure &amp; Hosting</h2>
  <p>The API is hosted on Render with DNS and traffic routing provided by Cloudflare. Standard operational network metadata (such as client IP addresses and request status) may be processed transiently for rate limiting, abuse prevention, and service reliability. Prayer timetables may be cached temporarily in Redis to reduce upstream requests.</p>

  <h2>Garmin Disclaimer</h2>
  <p>Any data submitted by Mawaqit Face is submitted to RA Tech (or a custom server URL you configure) and not to Garmin. Garmin holds no responsibility or liability for the handling of that data.</p>

  <h2>Contact</h2>
  <p>For privacy questions or requests, email <a href="mailto:contact@ratech.dev">contact@ratech.dev</a>.</p>
</body>
</html>
"""


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/privacy", response_class=HTMLResponse, include_in_schema=False)
def privacy():
    return PRIVACY_HTML

