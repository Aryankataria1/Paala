"""The nightly scan: forecast -> risk -> advice for every registered field."""

from datetime import datetime

from .advice import make_advice
from .forecast import get_overnight
from .risk import assess


def scan_field(farmer: dict, night_of: datetime | None = None) -> dict:
    hours = get_overnight(float(farmer["lat"]), float(farmer["lon"]), night_of)
    risk = assess(hours, farmer["crop"], farmer["stage"])
    advice = make_advice(farmer, risk)
    return {"farmer_id": farmer["farmer_id"], "risk": risk, "advice": advice}


def scan_all(farmers: list[dict], night_of: datetime | None = None) -> list[dict]:
    results = []
    for f in farmers:
        try:
            results.append(scan_field(f, night_of))
        except Exception as e:  # one bad field must not stop the scan
            results.append({"farmer_id": f.get("farmer_id"), "error": str(e)})
    return results
