"""The nightly scan: forecast -> risk -> advice for every registered field."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date

from .advice import make_advice
from .forecast import DEMO_NIGHT, get_overnight
from .risk import assess


def parse_night(value: str | None) -> date | None:
    """'demo' -> last winter's frost night, 'YYYY-MM-DD' -> that night, None -> tonight."""
    if not value or value == "tonight":
        return None
    if value == "demo":
        return DEMO_NIGHT
    return date.fromisoformat(value)


def scan_field(farmer: dict, night_of: date | None = None) -> dict:
    try:
        hours = get_overnight(float(farmer["lat"]), float(farmer["lon"]), night_of)
        risk = assess(hours, farmer["crop"], farmer["stage"])
        return {"farmer_id": farmer["farmer_id"], "farmer": farmer,
                "risk": risk, "advice": make_advice(farmer, risk)}
    except Exception as e:  # one bad field must not stop the scan
        return {"farmer_id": farmer.get("farmer_id"), "farmer": farmer, "error": str(e)}


def scan_all(farmers: list[dict], night_of: date | None = None) -> list[dict]:
    with ThreadPoolExecutor(max_workers=8) as pool:
        return list(pool.map(lambda f: scan_field(f, night_of), farmers))
