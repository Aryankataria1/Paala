"""HTTP routes shared by the Lambda API and the local dev server (no AWS imports).

GET /fields                       registered fields
GET /scan?night=tonight|demo|YYYY-MM-DD   run the frost scan for every field
GET /risk?lat=&lon=&crop=&stage=[&night=]  one-off check for any location
GET /crops                        supported crops and stages
"""

from .advice import make_advice
from .crops import CROPS
from .forecast import get_overnight
from .risk import assess
from .scan import parse_night, scan_all


def route(path: str, q: dict, load_fields) -> tuple[int, object]:
    try:
        if path == "/fields":
            return 200, load_fields()
        if path == "/crops":
            return 200, CROPS
        if path == "/scan":
            night = parse_night(q.get("night"))
            return 200, {"night": night.isoformat() if night else "tonight",
                         "results": scan_all(load_fields(), night)}
        if path == "/risk":
            farmer = {"name": q.get("name", "किसान"), "village": q.get("village", "आपके गांव"),
                      "lat": float(q["lat"]), "lon": float(q["lon"]),
                      "crop": q["crop"], "stage": q["stage"]}
            hours = get_overnight(farmer["lat"], farmer["lon"], parse_night(q.get("night")))
            risk = assess(hours, farmer["crop"], farmer["stage"])
            return 200, {"risk": risk, "advice": make_advice(farmer, risk)}
        return 404, {"error": "not found"}
    except (KeyError, ValueError) as e:
        return 400, {"error": f"bad request: {e}"}
