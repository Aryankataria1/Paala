"""Overnight weather from Open-Meteo (free, no API key). Stdlib only.

Tonight / upcoming nights -> forecast API.
Past nights (older than ~5 days) -> historical archive API, so a real frost
night can be replayed through the same pipeline for demos and backtesting.
"""

import json
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
BASE = ["temperature_2m", "dew_point_2m", "relative_humidity_2m",
        "cloud_cover", "wind_speed_10m"]
FIELDS = BASE + ["soil_temperature_0cm"]

# Last winter's coldest night across the demo farms (archive data).
DEMO_NIGHT = date(2026, 1, 11)


def _get(url: str, params: dict) -> dict:
    with urllib.request.urlopen(f"{url}?{urllib.parse.urlencode(params)}", timeout=20) as r:
        return json.loads(r.read())["hourly"]


def fetch_hourly(lat: float, lon: float, night_of: date) -> dict:
    params = {"latitude": lat, "longitude": lon, "timezone": "Asia/Kolkata",
              "start_date": night_of.isoformat(),
              "end_date": (night_of + timedelta(days=1)).isoformat()}
    if night_of < date.today() - timedelta(days=5):
        return _get(ARCHIVE_URL, {**params, "hourly": ",".join(BASE)})
    return _get(FORECAST_URL, {**params, "hourly": ",".join(FIELDS)})


def overnight_window(hourly: dict, night_of: date) -> list[dict]:
    """Hours from 18:00 on `night_of` to 09:00 the next morning (IST)."""
    start = datetime.combine(night_of, datetime.min.time()).replace(hour=18)
    end = start + timedelta(hours=15)
    rows = []
    for i, t in enumerate(hourly["time"]):
        if start <= datetime.fromisoformat(t) <= end:
            rows.append({"time": t, **{k: (hourly[k][i] if k in hourly else None) for k in FIELDS}})
    return [r for r in rows if r["temperature_2m"] is not None]


def get_overnight(lat: float, lon: float, night_of: date | None = None) -> list[dict]:
    night_of = night_of or date.today()
    return overnight_window(fetch_hourly(lat, lon, night_of), night_of)
