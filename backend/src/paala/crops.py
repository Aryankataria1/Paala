"""Crop and growth-stage frost sensitivity.

critical_c = approximate canopy/ground temperature (deg C) at or below which
frost injury becomes likely for that crop stage. These are guideline values
compiled for a prototype; validate against local KVK / ICAR advisories before
real-world use.
"""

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
            "fruiting": {"critical_c": 1.0, "label_hi": "फल लगना"},
        },
    },
}


def get_stage(crop: str, stage: str) -> dict:
    try:
        c = CROPS[crop]
        s = c["stages"][stage]
    except KeyError as e:
        raise ValueError(f"Unknown crop/stage: {crop}/{stage}") from e
    return {**s, "crop": crop, "stage": stage,
            "crop_en": c["name_en"], "crop_hi": c["name_hi"]}
