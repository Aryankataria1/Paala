"""Turns a risk assessment into short Hindi advice for one farmer.

Uses Amazon Bedrock when PAALA_USE_BEDROCK=1, otherwise (or on any error)
falls back to fixed Hindi templates so the pipeline always produces a message.
"""

import json
import os

LEVEL_HI = {"SEVERE": "भारी पाला", "WARNING": "पाले की चेतावनी",
            "WATCH": "पाले की संभावना", "SAFE": "पाले का खतरा नहीं"}

ACTIONS_HI = {
    "irrigate": "आज शाम 5 से 7 बजे के बीच खेत में हल्की सिंचाई करें। नम मिट्टी रात में गर्मी बनाए रखती है।",
    "smoke": "{start} से {end} तक खेत की मेड़ पर हवा की दिशा में थोड़ा धुआं करें। पराली न जलाएं।",
    "cover": "नर्सरी और छोटे पौधों को पुआल या पॉलीथीन से ढक दें।",
    "watch": "रात में मौसम पर नज़र रखें। खेत सूखा हो तो हल्की सिंचाई कर दें।",
}

ACTIONS_BY_LEVEL = {
    "SEVERE": ["irrigate", "smoke", "cover"],
    "WARNING": ["irrigate", "cover"],
    "WATCH": ["watch"],
    "SAFE": [],
}

# Covering is practical only for nurseries and young vegetable plants, not a field of wheat.
COVERABLE_CROPS = {"tomato"}


def deg(c: float) -> str:
    """Whole degrees for speech and text: -0.2 -> '0°C', never '-0°C'."""
    return f"{round(c)}°C"


def of_hi(label: str) -> str:
    """Oblique form before 'की': 'चना' -> 'चने', 'फली भरना' -> 'फली भरने'."""
    return label[:-2] + "ने" if label.endswith("ना") else label


def clock_hi(h: int) -> str:
    h %= 24
    part = "सुबह" if 4 <= h < 12 else "दोपहर" if 12 <= h < 16 else "शाम" if 16 <= h < 20 else "रात"
    return f"{part} {h % 12 or 12} बजे"


def hour_hi(iso: str) -> str:
    return clock_hi(int(iso[11:13]))


def action_keys(risk: dict) -> list[str]:
    """Safe actions for this risk level and crop."""
    overcast = "overcast" in (risk.get("coldest") or {}).get("factors", [])
    return [a for a in ACTIONS_BY_LEVEL[risk["level"]]
            if (a != "cover" or risk.get("crop") in COVERABLE_CROPS)
            and (a != "smoke" or not overcast)]  # smoke does nothing under cloud or fog


def action_text(key: str, risk: dict) -> str:
    """One action in Hindi; smoke is timed to the three hours before the coldest hour."""
    if key == "smoke":
        h = int(risk["coldest"]["time"][11:13])
        return ACTIONS_HI["smoke"].format(start=clock_hi(h - 3), end=clock_hi(h))
    return ACTIONS_HI[key]


def action_lines(risk: dict) -> list[str]:
    return [action_text(a, risk) for a in action_keys(risk)]


def template_advice(farmer: dict, risk: dict) -> str:
    c = risk["coldest"]
    if risk["level"] == "SAFE":
        return (f"{farmer['name']} जी, आज रात आपकी {of_hi(risk['crop_hi'])} की फसल पर "
                f"पाले का खतरा नहीं है। न्यूनतम तापमान लगभग {deg(c['air_c'])} रहेगा।")
    crop = f"आपकी {of_hi(risk['crop_hi'])} की फसल ({risk['stage_hi']})"
    if risk["level"] == "WATCH":  # close to the limit, not past it: no alarm
        return (f"{farmer['name']} जी, आज रात {farmer['village']} में {hour_hi(c['time'])} के आसपास "
                f"फसल के पास तापमान लगभग {deg(c['canopy_c'])} रहेगा। यह {crop} की सीमा "
                f"{deg(risk['critical_c'])} के करीब है, पर अभी नुकसान की संभावना कम है। "
                + " ".join(action_lines(risk)))
    lines = [
        f"{farmer['name']} जी, {LEVEL_HI[risk['level']]}! आज रात {farmer['village']} में "
        f"{hour_hi(c['time'])} के आसपास फसल के पास तापमान लगभग {deg(c['canopy_c'])} तक गिर सकता है।",
        f"{crop} इस समय पाले से नुकसान झेल सकती है।",
    ]
    lines += action_lines(risk)
    return " ".join(lines)


PROMPT = """You are Paala, a frost-warning assistant for small farmers in North India.
Write a short, warm voice message in simple Hindi (Devanagari), max 70 words,
addressed to the farmer by name. State the danger, when it peaks, and ONLY the
recommended actions listed below, in plain words. No chemicals, no English
words, no markdown.

Facts (JSON):
{facts}
"""


def bedrock_advice(farmer: dict, risk: dict) -> str:
    import boto3  # available in Lambda; imported lazily for local runs

    facts = {
        "farmer": farmer["name"], "village": farmer["village"],
        "crop": risk["crop_hi"], "stage": risk["stage_hi"], "level": LEVEL_HI[risk["level"]],
        "coldest_time": hour_hi(risk["coldest"]["time"]),
        "canopy_temp_c": risk["coldest"]["canopy_c"],
        "recommended_actions": action_lines(risk),
    }
    client = boto3.client("bedrock-runtime", region_name=os.environ.get("PAALA_BEDROCK_REGION", "us-east-1"))
    resp = client.converse(
        modelId=os.environ.get("PAALA_BEDROCK_MODEL", "amazon.nova-lite-v1:0"),
        messages=[{"role": "user", "content": [
            {"text": PROMPT.format(facts=json.dumps(facts, ensure_ascii=False))}]}],
        inferenceConfig={"maxTokens": 400, "temperature": 0.3},
    )
    return resp["output"]["message"]["content"][0]["text"].strip()


def make_advice(farmer: dict, risk: dict) -> dict:
    if os.environ.get("PAALA_USE_BEDROCK") == "1" and risk["level"] != "SAFE":
        try:
            return {"text": bedrock_advice(farmer, risk), "source": "bedrock"}
        except Exception as e:  # never let the LLM break an alert
            print(f"bedrock fallback: {e}")
    return {"text": template_advice(farmer, risk), "source": "template"}
