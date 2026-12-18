"""HTTP routes shared by the Lambda API and the local dev server (no AWS imports).

GET  /fields                          registered fields (contacts masked)
GET  /scan?night=tonight|demo|YYYY-MM-DD   frost scan for every field
GET  /farmer?id=&night=               one field: tonight's risk, advice and 5-night outlook
GET  /share?id=&night=                WhatsApp click-to-send link with the Hindi alert
GET  /risk?lat=&lon=&crop=&stage=[&night=]  one-off check for any location
GET  /crops                           supported crops, stages and growth calendar
POST /ask {farmer_id, question, night?}     answer a farmer's question in Hindi
POST /fields {name, village, lat, lon, crop, sowing_date, phone?, email?}   register a field
POST /fields/edit {farmer_id, name, village, lat, lon, crop, sowing_date, ...}   change a field
POST /fields/delete {farmer_id}       remove a field (its alerts stop)
POST /contact {farmer_id, phone?, email?}   add or change a farmer's alert contacts

Deployed, every route that changes data or reveals a phone number (POST /fields*, /contact,
/share, the send buttons) needs an officer signed in with Amazon Cognito; API Gateway checks
the token before this code runs (template.yaml). Reading stays public.
"""

import re
import urllib.parse
import uuid
from datetime import date, timedelta

from .advice import make_advice
from .ask import answer
from .crops import CALENDAR, CROPS, get_stage
from .forecast import DEMO_NIGHT, get_overnight
from .risk import assess
from .scan import outlook, parse_night, scan_all, scan_field

PHONE_RE = re.compile(r"^(?:\+?91)?([6-9]\d{9})$")
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[a-zA-Z]{2,}$")


def clean_phone(raw) -> str | None:
    """Indian mobile number -> '+91XXXXXXXXXX'. Empty -> None."""
    digits = re.sub(r"[\s\-()]", "", str(raw or ""))
    if not digits:
        return None
    m = PHONE_RE.match(digits)
    if not m:
        raise ValueError("phone must be a 10-digit Indian mobile number")
    return "+91" + m.group(1)


def clean_email(raw) -> str | None:
    email = str(raw or "").strip().lower()
    if not email:
        return None
    if len(email) > 120 or not EMAIL_RE.match(email):
        raise ValueError("email address is not valid")
    return email


def mask_phone(p: str) -> str:
    return f"+91 ••••• •{p[-4:]}"


def mask_email(e: str) -> str:
    user, _, domain = e.partition("@")
    return f"{user[:2]}•••@{domain}"


def public(farmer: dict) -> dict:
    """A field as shown on the public dashboard: contacts masked."""
    f = {k: v for k, v in farmer.items() if k not in ("phone", "email", "tg_chats", "wa_last_in", "wa_last_msg")}
    if farmer.get("tg_chats"):
        f["telegram_connected"] = len(farmer["tg_chats"])
    if farmer.get("phone"):
        f["phone_masked"] = mask_phone(farmer["phone"])
    if farmer.get("email"):
        f["email_masked"] = mask_email(farmer["email"])
    if farmer.get("farmer_id") in DEMO_FIELDS:
        f["demo"] = True
    return f


# The seven demo farms the README, video and judges rely on. They can't be edited or removed
# from the dashboard (deploy.ps1 also resets their details); officers try both on their own fields.
DEMO_FIELDS = {f"f00{i}" for i in range(1, 8)}


def field_details(body: dict) -> dict:
    """Validate a field's name, place, crop and sowing date (used to register and to edit)."""
    name = str(body.get("name", "")).strip()
    village = str(body.get("village", "")).strip()
    if not (1 <= len(name) <= 40 and 1 <= len(village) <= 60):
        raise ValueError("name and village are required")
    lat, lon = round(float(body["lat"]), 4), round(float(body["lon"]), 4)
    if not (6 <= lat <= 37.5 and 68 <= lon <= 97.5):
        raise ValueError("location must be in India")
    crop = body.get("crop")
    if crop not in CALENDAR:
        raise ValueError(f"unknown crop: {crop}")
    out = {"name": name, "village": village, "lat": lat, "lon": lon, "crop": crop}
    if body.get("sowing_date"):
        sowing = date.fromisoformat(str(body["sowing_date"]))
        if not (date.today() - timedelta(days=300) <= sowing <= date.today()):
            raise ValueError("sowing date must be within the last 300 days")
        out["sowing_date"] = sowing.isoformat()
    elif body.get("stage"):
        get_stage(crop, body["stage"])  # legacy: a fixed stage
        out["stage"] = body["stage"]
    else:
        raise ValueError("sowing date is required")
    for key in ("district", "state"):
        if body.get(key):
            out[key] = str(body[key]).strip()[:60]
    return out


def new_field(body: dict) -> dict:
    """Validate a registration and return the field record to store."""
    field = {"farmer_id": "f" + uuid.uuid4().hex[:8], "lang": "hi", **field_details(body)}
    for key, clean in (("phone", clean_phone), ("email", clean_email)):
        value = clean(body.get(key))
        if value:
            field[key] = value
    return field


def edited_field(farmer: dict, body: dict) -> dict:
    """The stored field with new details; contacts, Telegram chats and the id are kept."""
    details = field_details(body)
    kept = {k: v for k, v in farmer.items()
            if k not in ("name", "village", "lat", "lon", "crop", "sowing_date", "stage", "district", "state")}
    return {**kept, **details}


def share_text(r: dict, site_url: str = "", night: date | None = None) -> str:
    """The alert as plain text, with a link to the farmer's own page (Listen + questions).

    The page makes a fresh Polly link on every visit, so the message never carries a
    short-lived S3 link that stops working an hour after 5 PM.
    """
    text = r["advice"]["text"]
    if site_url:
        demo = "&night=demo" if night == DEMO_NIGHT else ""
        text += f"\n\n🔊 सुनें और सवाल पूछें: {site_url}/farmer.html?id={r['farmer_id']}{demo}"
    return text


def _find(load_fields, farmer_id):
    return next((f for f in load_fields() if f["farmer_id"] == farmer_id), None)


def route(path: str, q: dict, load_fields, body: dict | None = None,
          save_field=None, on_email=None, decorate=None, site_url: str = "",
          delete_field=None) -> tuple[int, object]:
    """`decorate(results, night)` lets the Lambda attach the alert actually sent (and its voice)."""
    decorate = decorate or (lambda results, night: None)
    try:
        if path == "/fields" and body is not None:
            if save_field is None:
                return 405, {"error": "registration not available"}
            field = new_field(body)
            save_field(field)
            if field.get("email") and on_email:
                on_email(field)
            return 201, public(field)
        if path in ("/fields/edit", "/fields/delete"):
            if body is None or save_field is None or delete_field is None:
                return 405, {"error": "use POST"}
            farmer = _find(load_fields, body.get("farmer_id"))
            if farmer is None:
                return 404, {"error": "unknown farmer"}
            if farmer["farmer_id"] in DEMO_FIELDS:
                return 403, {"error": "this is a demo farm; register your own field to try editing or removing"}
            if path == "/fields/delete":
                delete_field(farmer["farmer_id"])
                return 200, {"deleted": farmer["farmer_id"]}
            updated = edited_field(farmer, body)
            save_field(updated)
            return 200, public(updated)
        if path == "/contact":
            if body is None or save_field is None:
                return 405, {"error": "use POST"}
            farmer = _find(load_fields, body["farmer_id"])
            if farmer is None:
                return 404, {"error": "unknown farmer"}
            updated = dict(farmer)
            for key, clean in (("phone", clean_phone), ("email", clean_email)):
                if key in body:
                    value = clean(body[key])
                    if value:
                        updated[key] = value
                    else:
                        updated.pop(key, None)
            save_field(updated)
            if updated.get("email") and updated.get("email") != farmer.get("email") and on_email:
                on_email(updated)
            return 200, public(updated)
        if path == "/ask":
            if body is None:
                return 405, {"error": "use POST"}
            farmer = _find(load_fields, body["farmer_id"])
            if farmer is None:
                return 404, {"error": "unknown farmer"}
            night = parse_night(body.get("night"))
            r = scan_field(farmer, night)
            if "error" in r:
                return 502, {"error": r["error"]}
            try:
                ahead = outlook(farmer, night)
            except Exception as e:  # the answer still works without the outlook
                print(f"outlook failed: {e}")
                ahead = None
            return 200, {"question": body["question"],
                         "answer": answer(body["question"], farmer, r["risk"], ahead)}
        if path == "/fields":
            return 200, [public(f) for f in load_fields()]
        if path == "/crops":
            return 200, {k: {**c, "calendar": CALENDAR[k]} for k, c in CROPS.items()}
        if path == "/scan":
            night = parse_night(q.get("night"))
            results = scan_all(load_fields(), night)
            decorate(results, night)
            for r in results:
                r["farmer"] = public(r["farmer"])
            return 200, {"night": night.isoformat() if night else "tonight", "results": results}
        if path == "/farmer":
            farmer = _find(load_fields, q.get("id"))
            if farmer is None:
                return 404, {"error": "unknown farmer"}
            night = parse_night(q.get("night"))
            r = scan_field(farmer, night)
            if "error" in r:
                return 502, {"error": r["error"]}
            decorate([r], night)
            r["farmer"] = public(farmer)
            r["outlook"] = outlook(farmer, night)
            return 200, r
        if path == "/share":
            farmer = _find(load_fields, q.get("id"))
            if farmer is None:
                return 404, {"error": "unknown farmer"}
            night = parse_night(q.get("night"))
            r = scan_field(farmer, night)
            if "error" in r:
                return 502, {"error": r["error"]}
            decorate([r], night)
            text = share_text(r, site_url, night)
            phone = (farmer.get("phone") or "").lstrip("+")
            url = (f"https://wa.me/{phone}" if phone else "https://wa.me/") + \
                "?text=" + urllib.parse.quote(text)
            return 200, {"whatsapp_url": url, "text": text, "has_phone": bool(phone)}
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
