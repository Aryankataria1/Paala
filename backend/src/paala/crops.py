"""Crop and growth-stage frost sensitivity.

critical_c = approximate canopy/ground temperature (deg C) at or below which
frost injury becomes likely for that crop stage. These are guideline values
compiled for a prototype; validate against local KVK / ICAR advisories before
real-world use.
"""

from datetime import date

CROPS = {
    "mustard": {
        "name_en": "Mustard",
        "name_hi": "सरसों",
        "stages": {
            "vegetative": {"critical_c": -2.0, "label_hi": "बढ़वार"},
            "flowering": {"critical_c": 0.0, "label_hi": "फूल आना"},
            "pod_filling": {"critical_c": 0.0, "label_hi": "फली भरना"},
        },
    },
    "potato": {
        "name_en": "Potato",
        "name_hi": "आलू",
        "stages": {
            "vegetative": {"critical_c": -1.0, "label_hi": "बढ़वार"},
            "tuber_bulking": {"critical_c": -1.0, "label_hi": "कंद बनना"},
        },
    },
    "wheat": {
        "name_en": "Wheat",
        "name_hi": "गेहूं",
        "stages": {
            "tillering": {"critical_c": -6.0, "label_hi": "कल्ले निकलना"},
            "jointing": {"critical_c": -3.0, "label_hi": "गांठ बनना"},
            "flowering": {"critical_c": 0.0, "label_hi": "बाली/फूल आना"},
        },
    },
    "chickpea": {
        "name_en": "Chickpea",
        "name_hi": "चना",
        "stages": {
            "vegetative": {"critical_c": -2.0, "label_hi": "बढ़वार"},
            "flowering": {"critical_c": 2.0, "label_hi": "फूल आना"},
        },
    },
    "tomato": {
        "name_en": "Tomato",
        "name_hi": "टमाटर",
        "stages": {
            "nursery": {"critical_c": 2.0, "label_hi": "नर्सरी"},
            "vegetative": {"critical_c": 1.0, "label_hi": "रोपाई के बाद बढ़वार"},
            "fruiting": {"critical_c": 1.0, "label_hi": "फल लगना"},
        },
    },
}


# Growth calendar: day after sowing on which each stage starts, and the usual
# season length. Typical North Indian rabi timings (sowing Oct-Dec); prototype
# values, to be tuned per variety with KVK advice.
CALENDAR = {
    "mustard": {"stages": [("vegetative", 0), ("flowering", 40), ("pod_filling", 85)], "season_days": 135},
    "potato": {"stages": [("vegetative", 0), ("tuber_bulking", 35)], "season_days": 110},
    "wheat": {"stages": [("tillering", 0), ("jointing", 55), ("flowering", 85)], "season_days": 140},
    "chickpea": {"stages": [("vegetative", 0), ("flowering", 60)], "season_days": 140},
    "tomato": {"stages": [("nursery", 0), ("vegetative", 35), ("fruiting", 70)], "season_days": 180},
}


def stage_on(crop: str, sowing: date, on: date) -> dict:
    """Growth stage of `crop` sown on `sowing`, on the night of `on`.

    A night from an earlier season (e.g. replaying last January) is moved forward
    by whole years, so it lands at the same point in this season.
    """
    if crop not in CALENDAR:
        raise ValueError(f"Unknown crop: {crop}")
    days = (on - sowing).days
    while days < 0:
        days += 365
    cal = CALENDAR[crop]
    stage, nxt = cal["stages"][0][0], None
    for i, (name, start) in enumerate(cal["stages"]):
        if days >= start:
            stage = name
            nxt = cal["stages"][i + 1] if i + 1 < len(cal["stages"]) else None
    return {
        "stage": stage, "days_after_sowing": days, "auto": True,
        "next_stage": nxt[0] if nxt else None,
        "next_stage_hi": CROPS[crop]["stages"][nxt[0]]["label_hi"] if nxt else None,
        "next_stage_in_days": nxt[1] - days if nxt else None,
        "near_harvest": days >= cal["season_days"],
    }


def resolve_stage(farmer: dict, on: date) -> dict:
    """Stage for a field: from its sowing date when known, else the stage it was registered with."""
    if farmer.get("sowing_date"):
        return stage_on(farmer["crop"], date.fromisoformat(str(farmer["sowing_date"])), on)
    return {"stage": farmer["stage"], "auto": False}


def get_stage(crop: str, stage: str) -> dict:
    try:
        c = CROPS[crop]
        s = c["stages"][stage]
    except KeyError as e:
        raise ValueError(f"Unknown crop/stage: {crop}/{stage}") from e
    return {**s, "crop": crop, "stage": stage,
            "crop_en": c["name_en"], "crop_hi": c["name_hi"]}
