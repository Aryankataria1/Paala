"""Answer a farmer's question about tonight's frost risk for their own field.

Uses Amazon Bedrock when PAALA_USE_BEDROCK=1. Otherwise (or on any error) a
keyword-based Hindi responder answers the common questions from the same facts.
"""

import json
import os

from .advice import ACTIONS_BY_LEVEL, ACTIONS_HI, LEVEL_HI, hour_hi

PROMPT = """You are Paala, a frost-warning assistant for small farmers in North India.
A farmer asked a question by voice. Answer in simple spoken Hindi (Devanagari),
max 60 words, warm and direct, using ONLY the facts below. Only recommend
actions from "recommended_actions"; never suggest chemicals or pesticides. If the
question is not about frost, weather or protecting this crop tonight, politely
say you can only help with frost and suggest calling the local Krishi Vigyan
Kendra. No markdown, no English words.

Facts (JSON):
{facts}

Farmer's question: {question}
"""


def _facts(farmer: dict, risk: dict) -> dict:
    c = risk["coldest"]
    return {
        "farmer": farmer["name"], "village": farmer["village"],
        "crop": risk["crop_hi"], "stage": risk["stage_hi"],
        "risk_level": LEVEL_HI[risk["level"]], "risk_score_0_100": risk["score"],
        "coldest_time": hour_hi(c["time"]),
        "coldest_crop_temp_c": c["canopy_c"], "coldest_air_temp_c": c["air_c"],
        "crop_damage_limit_c": risk["critical_c"],
        "recommended_actions": [ACTIONS_HI[a] for a in ACTIONS_BY_LEVEL[risk["level"]]],
    }


def bedrock_answer(question: str, farmer: dict, risk: dict) -> str:
    import boto3

    client = boto3.client("bedrock-runtime", region_name=os.environ.get("PAALA_BEDROCK_REGION", "us-east-1"))
    resp = client.converse(
        modelId=os.environ.get("PAALA_BEDROCK_MODEL", "amazon.nova-lite-v1:0"),
        messages=[{"role": "user", "content": [{"text": PROMPT.format(
            facts=json.dumps(_facts(farmer, risk), ensure_ascii=False), question=question)}]}],
        inferenceConfig={"maxTokens": 300, "temperature": 0.3},
    )
    return resp["output"]["message"]["content"][0]["text"].strip()


def _has(q: str, *words: str) -> bool:
    return any(w in q for w in words)


def rule_answer(question: str, farmer: dict, risk: dict) -> str:
    q = question.lower()
    c, lvl = risk["coldest"], risk["level"]
    acts = ACTIONS_BY_LEVEL[lvl]
    name = f"{farmer['name']} जी"
    at_risk = lvl in ("SEVERE", "WARNING")

    if _has(q, "सिंचाई", "पानी", "irrigat", "water", "sinchai", "pani"):
        if "irrigate" in acts:
            return f"{name}, हाँ। {ACTIONS_HI['irrigate']} भारी पानी न दें, बस हल्की सिंचाई काफी है।"
        if lvl == "WATCH":
            return f"{name}, आज खतरा कम है। खेत सूखा हो तो ही हल्की सिंचाई करें।"
        return f"{name}, आज रात पाले के लिए सिंचाई की ज़रूरत नहीं है।"
    if _has(q, "धुआं", "धुंआ", "धुआँ", "smoke", "dhua"):
        if "smoke" in acts:
            return f"{name}, {ACTIONS_HI['smoke']} सबसे ठंडा समय {hour_hi(c['time'])} के आसपास है।"
        return f"{name}, आज रात धुआं करने की ज़रूरत नहीं है।"
    if _has(q, "कब", "समय", "टाइम", "time", "when", "kab"):
        return (f"{name}, सबसे ज़्यादा ठंड {hour_hi(c['time'])} के आसपास होगी, जब फसल के पास "
                f"तापमान लगभग {c['canopy_c']:.0f}°C रहेगा।")
    if _has(q, "नुकसान", "खराब", "बचे", "damage", "loss", "nuksan"):
        if at_risk:
            return (f"{name}, आपकी {risk['crop_hi']} की फसल {risk['critical_c']:.0f}°C से नीचे खराब होने लगती है, "
                    f"और आज रात तापमान लगभग {c['canopy_c']:.0f}°C तक जा सकता है। "
                    f"{ACTIONS_HI[acts[0]]}")
        return f"{name}, आज रात नुकसान की संभावना कम है। तापमान फसल की सीमा से ऊपर रहेगा।"
    if _has(q, "ढक", "cover", "पॉलीथीन", "पुआल", "dhak"):
        if "cover" in acts:
            return f"{name}, हाँ। {ACTIONS_HI['cover']}"
        return f"{name}, आज रात ढकने की ज़रूरत नहीं है।"
    if _has(q, "पाला", "ठंड", "खतरा", "frost", "cold", "risk", "pala", "thand"):
        if lvl == "SAFE":
            return f"{name}, आज रात पाले का खतरा नहीं है। निश्चिंत रहें।"
        return (f"{name}, आज रात {LEVEL_HI[lvl]} है। {hour_hi(c['time'])} के आसपास फसल के पास "
                f"तापमान लगभग {c['canopy_c']:.0f}°C हो सकता है। " + " ".join(ACTIONS_HI[a] for a in acts))
    return (f"{name}, मैं पाले और आज रात फसल बचाने के बारे में मदद कर सकता हूं। "
            f"दूसरे सवालों के लिए अपने कृषि विज्ञान केंद्र से संपर्क करें।")


def answer(question: str, farmer: dict, risk: dict) -> dict:
    question = (question or "").strip()[:500]
    if not question:
        raise ValueError("empty question")
    if os.environ.get("PAALA_USE_BEDROCK") == "1":
        try:
            return {"text": bedrock_answer(question, farmer, risk), "source": "bedrock"}
        except Exception as e:
            print(f"bedrock fallback: {e}")
    return {"text": rule_answer(question, farmer, risk), "source": "rules"}
