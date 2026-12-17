"""Overnight forecast from Open-Meteo (free, no API key). Stdlib only."""

import json
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

OPEN_METEO = "https://api.open-meteo.com/v1/forecast"
HOURLY = ["temperature_2m", "dew_point_2m", "relative_humidity_2m",
          "cloud_cover", "wind_speed_10m", "soil_temperature_0cm"]


def fetch_hourly(lat: float, lon: float, days: int = 2) -> dict:
    q = urllib.parse.urlencode({
        "latitude": lat, "longitude": lon,
        "hourly": ",".join(HOURLY),
        "timezone": "Asia/Kolkata", "forecast_days": days,
    })
    with urllib.request.urlopen(f"{OPEN_METEO}?{q}", timeout=15) as r:
        return json.loads(r.read())["hourly"]


def overnight_window(hourly: dict, night_of: datetime | None = None) -> list[dict]:
    """Hours from 18:00 on `night_of` to 09:00 the next morning (IST)."""
    night_of = night_of or datetime.now()
    start = night_of.replace(hour=18, minute=0, second=0, microsecond=0)
    end = start + timedelta(hours=15)
    rows = []
    for i, t in enumerate(hourly["time"]):
        ts = datetime.fromisoformat(t)
        if start <= ts <= end:
            rows.append({"time": t, **{k: hourly[k][i] for k in HOURLY}})
    return rows


def get_overnight(lat: float, lon: float, night_of: datetime | None = None) -> list[dict]:
    return overnight_window(fetch_hourly(lat, lon), night_of)
