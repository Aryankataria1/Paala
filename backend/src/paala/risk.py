"""Frost risk engine.

Radiation frost forms on clear, calm, dry nights: the ground and crop canopy
lose heat to the sky and fall several degrees below the 2 m air temperature
that forecasts report. We estimate canopy temperature per hour, take the
night's minimum and compare it with the crop stage's critical temperature.
"""

from .crops import get_stage

LEVELS = [  # (max margin in deg C, level)
    (0.0, "SEVERE"),
    (1.5, "WARNING"),
    (3.0, "WATCH"),
]
OVERCAST = 80  # % cloud cover above which radiation frost is unlikely


def radiative_cooling(hour: dict) -> tuple[float, list[str]]:
    """Degrees by which the canopy is likely colder than 2 m air.

    Under an overcast sky (or fog) the clouds send heat back down, so the crop
    stays close to the air temperature whatever the wind does.
    """
    cloud = hour.get("cloud_cover") or 0
    wind = hour.get("wind_speed_10m") or 0
    t, dew = hour.get("temperature_2m"), hour.get("dew_point_2m")
    if cloud > OVERCAST:
        return 0.3, ["overcast"]
    cool, why = 1.0, []
    if cloud <= 20:
        cool += 2.0; why.append("clear_sky")
    elif cloud <= 50:
        cool += 1.0; why.append("partly_clear")
    if wind <= 5:
        cool += 1.0; why.append("calm_wind")
    elif wind <= 10:
        cool += 0.5; why.append("light_wind")
    if t is not None and dew is not None and t - dew >= 5:
        cool += 0.5; why.append("dry_air")
    return cool, why


def canopy_estimate(hour: dict) -> tuple[float, list[str]]:
    cool, why = radiative_cooling(hour)
    est = hour["temperature_2m"] - cool
    soil = hour.get("soil_temperature_0cm")
    if soil is not None and soil < est:
        est, why = soil, why + ["cold_surface"]
    return round(est, 1), why


def assess(hours: list[dict], crop: str, stage: str) -> dict:
    if not hours:
        raise ValueError("No overnight forecast hours")
    s = get_stage(crop, stage)
    coldest, timeline = None, []
    for h in hours:
        est, why = canopy_estimate(h)
        timeline.append({"time": h["time"], "air_c": h["temperature_2m"], "canopy_c": est})
        if coldest is None or est < coldest["canopy_c"]:
            coldest = {"time": h["time"], "canopy_c": est, "air_c": h["temperature_2m"],
                       "cloud_cover": h["cloud_cover"], "wind_kmh": h["wind_speed_10m"],
                       "factors": why}
    margin = round(coldest["canopy_c"] - s["critical_c"], 1)
    level = next((lvl for cap, lvl in LEVELS if margin <= cap), "SAFE")
    # 0 (safe) .. 100 (certain damage): +5 C margin -> 0, -2 C margin -> 100
    score = max(0, min(100, round((5 - margin) / 7 * 100)))
    return {
        "level": level, "score": score, "margin_c": margin,
        "critical_c": s["critical_c"], "crop": crop, "stage": stage,
        "crop_hi": s["crop_hi"], "stage_hi": s["label_hi"], "crop_en": s["crop_en"],
        "coldest": coldest, "timeline": timeline,
    }
