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
    "smoke": "रात 1 से 4 बजे के बीच खेत की मेड़ पर हवा की दिशा में थोड़ा धुआं करें।",
    "cover": "नर्सरी और छोटे पौधों को पुआल या पॉलीथीन से ढक दें।",
    "watch": "रात में मौसम पर नज़र रखें। खेत सूखा हो तो हल्की सिंचाई कर दें।",
}

ACTIONS_BY_LEVEL = {
    "SEVERE": ["irrigate", "smoke", "cover"],
    "WARNING": ["irrigate", "cover"],
    "WATCH": ["watch"],
    "SAFE": [],
}


def hour_hi(iso: str) -> str:
    h = int(iso[11:13])
    part = "सुबह" if 4 <= h < 12 else "दोपहर" if h < 16 else "शाम" if h < 20 else "रात"
    return f"{part} {h % 12 or 12} बजे"


def template_advice(farmer: dict, risk: dict) -> str:
    c = risk["coldest"]
    if risk["level"] == "SAFE":
        return (f"{farmer['name']} जी, आज रात आपकी {risk['crop_hi']} की फसल पर "
                f"पाले का खतरा नहीं है। न्यूनतम तापमान लगभग {c['air_c']:.0f}°C रहेगा।")
    lines = [
        f"{farmer['name']} जी, {LEVEL_HI[risk['level']]}! आज रात {farmer['village']} में "
        f"{hour_hi(c['time'])} के आसपास फसल के पास तापमान लगभग {c['canopy_c']:.0f}°C तक गिर सकता है।",
        f"आपकी {risk['crop_hi']} की फसल ({risk['stage_hi']}) इस समय पाले से नुकसान झेल सकती है।",
    ]
    lines += [ACTIONS_HI[a] for a in ACTIONS_BY_LEVEL[risk["level"]]]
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
        "recommended_actions": [ACTIONS_HI[a] for a in ACTIONS_BY_LEVEL[risk["level"]]],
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
