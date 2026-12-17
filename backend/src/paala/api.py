"""HTTP routes shared by the Lambda API and the local dev server (no AWS imports).

GET /fields                       registered fields
GET /scan?night=tonight|demo|YYYY-MM-DD   run the frost scan for every field
GET /risk?lat=&lon=&crop=&stage=[&night=]  one-off check for any location
GET /crops                        supported crops and stages
POST /ask {farmer_id, question, night?}   answer a farmer's question in Hindi
POST /fields {name, village, lat, lon, crop, stage}   register a farmer's field
"""

import uuid

from .advice import make_advice
from .ask import answer
from .crops import CROPS, get_stage
from .forecast import get_overnight
from .risk import assess
from .scan import parse_night, scan_all, scan_field


def new_field(body: dict) -> dict:
    """Validate a registration and return the field record to store."""
    name = str(body.get("name", "")).strip()
    village = str(body.get("village", "")).strip()
    if not (1 <= len(name) <= 40 and 1 <= len(village) <= 40):
        raise ValueError("name and village are required (max 40 characters)")
    lat, lon = round(float(body["lat"]), 4), round(float(body["lon"]), 4)
    if not (6 <= lat <= 37.5 and 68 <= lon <= 97.5):
        raise ValueError("location must be in India")
    get_stage(body["crop"], body["stage"])  # raises ValueError if unknown
    return {"farmer_id": "f" + uuid.uuid4().hex[:8], "name": name, "village": village,
            "lat": lat, "lon": lon, "crop": body["crop"], "stage": body["stage"], "lang": "hi"}


def route(path: str, q: dict, load_fields, body: dict | None = None,
          save_field=None) -> tuple[int, object]:
    try:
        if path == "/fields" and body is not None:
            if save_field is None:
                return 405, {"error": "registration not available"}
            field = new_field(body)
            save_field(field)
            return 201, field
        if path == "/ask":
            if body is None:
                return 405, {"error": "use POST"}
            farmer = next((f for f in load_fields() if f["farmer_id"] == body["farmer_id"]), None)
            if farmer is None:
                return 404, {"error": "unknown farmer"}
            r = scan_field(farmer, parse_night(body.get("night")))
            if "error" in r:
                return 502, {"error": r["error"]}
            return 200, {"question": body["question"], "answer": answer(body["question"], farmer, r["risk"])}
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
