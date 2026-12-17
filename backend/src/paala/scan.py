"""The nightly scan: forecast -> risk -> advice for every registered field."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date

from .advice import make_advice
from .crops import resolve_stage
from .forecast import DEMO_NIGHT, get_nights, get_overnight, get_overnight_many
from .risk import assess


def parse_night(value: str | None) -> date | None:
    """'demo' -> last winter's frost night, 'YYYY-MM-DD' -> that night, None -> tonight."""
    if not value or value == "tonight":
        return None
    if value == "demo":
        return DEMO_NIGHT
    return date.fromisoformat(value)


def _result(farmer: dict, hours: list[dict], night_of: date | None = None) -> dict:
    try:
        growth = resolve_stage(farmer, night_of or date.today())
        risk = assess(hours, farmer["crop"], growth["stage"])
        risk["growth"] = growth
        return {"farmer_id": farmer["farmer_id"], "farmer": farmer,
                "risk": risk, "advice": make_advice(farmer, risk)}
    except Exception as e:  # one bad field must not stop the scan
        return {"farmer_id": farmer.get("farmer_id"), "farmer": farmer, "error": str(e)}


def scan_field(farmer: dict, night_of: date | None = None) -> dict:
    try:
        hours = get_overnight(float(farmer["lat"]), float(farmer["lon"]), night_of)
    except Exception as e:
        return {"farmer_id": farmer.get("farmer_id"), "farmer": farmer, "error": str(e)}
    return _result(farmer, hours, night_of)


def outlook(farmer: dict, first: date | None = None, n: int = 5) -> list[dict]:
    """Frost risk for the next `n` nights (the stage can change within the window)."""
    first = first or date.today()
    out = []
    for night, hours in get_nights(float(farmer["lat"]), float(farmer["lon"]), first, n):
        if not hours:
            continue
        growth = resolve_stage(farmer, night)
        k = assess(hours, farmer["crop"], growth["stage"])
        out.append({"night": night.isoformat(), "level": k["level"], "score": k["score"],
                    "stage": growth["stage"], "stage_hi": k["stage_hi"],
                    "coldest_c": k["coldest"]["canopy_c"], "air_c": k["coldest"]["air_c"],
                    "time": k["coldest"]["time"]})
    return out


def scan_all(farmers: list[dict], night_of: date | None = None) -> list[dict]:
    """One weather request for all fields, then risk + advice per field in parallel."""
    if not farmers:
        return []
    try:
        nights = get_overnight_many([(float(f["lat"]), float(f["lon"])) for f in farmers], night_of)
    except Exception as e:
        return [{"farmer_id": f.get("farmer_id"), "farmer": f, "error": f"weather unavailable: {e}"}
                for f in farmers]
    with ThreadPoolExecutor(max_workers=8) as pool:  # parallel Bedrock calls when enabled
        return list(pool.map(lambda fh: _result(*fh, night_of), zip(farmers, nights)))
