"""Overnight weather from Open-Meteo (free, no API key). Stdlib only.

Tonight / upcoming nights -> forecast API.
Past nights (older than ~5 days) -> historical archive API, so a real frost
night can be replayed through the same pipeline for demos and backtesting.

All fields are fetched in ONE multi-location request (Open-Meteo accepts
comma-separated coordinates), with retries on rate limits and a cache:
past nights never change, forecasts are reused for 30 minutes.
"""

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
BASE = ["temperature_2m", "dew_point_2m", "relative_humidity_2m",
        "cloud_cover", "wind_speed_10m"]
FIELDS = BASE + ["soil_temperature_0cm"]
FORECAST_TTL_S = 30 * 60

# Last winter's coldest night across the demo farms (archive data).
DEMO_NIGHT = date(2026, 1, 11)

_cache: dict[tuple, tuple[float, dict]] = {}


def _get_json(url: str, params: dict, attempts: int = 4):
    full = f"{url}?{urllib.parse.urlencode(params)}"
    for i in range(attempts):
        try:
            with urllib.request.urlopen(full, timeout=20) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code != 429 and e.code < 500 or i == attempts - 1:
                raise
        except (urllib.error.URLError, TimeoutError):
            if i == attempts - 1:
                raise
        time.sleep(1.5 * 2 ** i)  # 1.5 s, 3 s, 6 s


def _is_past(night_of: date) -> bool:
    return night_of < date.today() - timedelta(days=5)


def fetch_hourly_many(coords: list[tuple[float, float]], night_of: date) -> list[dict]:
    """Hourly weather for several (lat, lon) points in one request, in input order."""
    key_of = lambda c: (round(c[0], 4), round(c[1], 4), night_of)  # noqa: E731
    ttl = float("inf") if _is_past(night_of) else FORECAST_TTL_S
    now = time.time()
    missing = [c for c in dict.fromkeys(coords)
               if key_of(c) not in _cache or now - _cache[key_of(c)][0] > ttl]
    if missing:
        params = {"latitude": ",".join(str(c[0]) for c in missing),
                  "longitude": ",".join(str(c[1]) for c in missing),
                  "timezone": "Asia/Kolkata", "start_date": night_of.isoformat(),
                  "end_date": (night_of + timedelta(days=1)).isoformat()}
        if _is_past(night_of):
            data = _get_json(ARCHIVE_URL, {**params, "hourly": ",".join(BASE)})
        else:
            data = _get_json(FORECAST_URL, {**params, "hourly": ",".join(FIELDS)})
        locations = data if isinstance(data, list) else [data]
        for c, loc in zip(missing, locations):
            _cache[key_of(c)] = (now, loc["hourly"])
    return [_cache[key_of(c)][1] for c in coords]


def overnight_window(hourly: dict, night_of: date) -> list[dict]:
    """Hours from 18:00 on `night_of` to 09:00 the next morning (IST)."""
    start = datetime.combine(night_of, datetime.min.time()).replace(hour=18)
    end = start + timedelta(hours=15)
    rows = []
    for i, t in enumerate(hourly["time"]):
        if start <= datetime.fromisoformat(t) <= end:
            rows.append({"time": t, **{k: (hourly[k][i] if k in hourly else None) for k in FIELDS}})
    return [r for r in rows if r["temperature_2m"] is not None]


def get_overnight_many(coords: list[tuple[float, float]], night_of: date | None = None) -> list[list[dict]]:
    night_of = night_of or date.today()
    return [overnight_window(h, night_of) for h in fetch_hourly_many(coords, night_of)]


def get_overnight(lat: float, lon: float, night_of: date | None = None) -> list[dict]:
    return get_overnight_many([(lat, lon)], night_of)[0]


def get_nights(lat: float, lon: float, first: date | None = None, n: int = 5) -> list[tuple[date, list[dict]]]:
    """Overnight windows for `n` consecutive nights, from ONE request (forecast or archive)."""
    first = first or date.today()
    last = first + timedelta(days=n)
    key = (round(lat, 4), round(lon, 4), first, n)
    ttl = float("inf") if _is_past(last) else FORECAST_TTL_S
    now = time.time()
    if key not in _cache or now - _cache[key][0] > ttl:
        params = {"latitude": lat, "longitude": lon, "timezone": "Asia/Kolkata",
                  "start_date": first.isoformat(), "end_date": last.isoformat()}
        if _is_past(last):
            data = _get_json(ARCHIVE_URL, {**params, "hourly": ",".join(BASE)})
        else:
            data = _get_json(FORECAST_URL, {**params, "hourly": ",".join(FIELDS)})
        _cache[key] = (now, data["hourly"])
    hourly = _cache[key][1]
    return [(first + timedelta(days=i), overnight_window(hourly, first + timedelta(days=i))) for i in range(n)]
