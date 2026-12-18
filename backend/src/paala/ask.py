"""Answer a farmer's question about tonight's frost risk for their own field.

Uses Amazon Bedrock when PAALA_USE_BEDROCK=1. Otherwise (or on any error) a
keyword-based Hindi responder answers the common questions from the same facts.
"""

import json
import os
import re
from datetime import date

from .advice import ACTIONS_HI, LEVEL_HI, action_keys, action_lines, action_text, deg, hour_hi, of_hi

PROMPT = """You are Paala, a frost-warning assistant for small farmers in North India.
A farmer asked a question by voice. Answer in simple spoken Hindi (Devanagari),
max 60 words, warm and direct, using ONLY the facts below. Only recommend
actions from "recommended_actions"; never suggest chemicals or pesticides. If the
question is about the coming nights, use "next_nights". If it is about the
crop's growth stage, use "growth". If it is not about frost, cold, weather or
caring for this crop in winter, politely say so and suggest the Kisan Call Centre
(1800-180-1551, free) or the local Krishi Vigyan Kendra. No markdown, no English words.

Facts (JSON):
{facts}

Farmer's question: {question}
"""


WEEKDAY_HI = ["सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"]


def night_hi(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{WEEKDAY_HI[d.weekday()]} ({d.day}) रात"


def _facts(farmer: dict, risk: dict, outlook: list | None = None) -> dict:
    c = risk["coldest"]
    g = risk.get("growth") or {}
    return {
        "growth": {k: g[k] for k in ("days_after_sowing", "next_stage_hi", "next_stage_in_days") if g.get(k) is not None},
        "next_nights": [{"night": night_hi(n["night"]), "risk": LEVEL_HI[n["level"]],
                         "crop_temp_c": n["coldest_c"]} for n in (outlook or [])],
        "farmer": farmer["name"], "village": farmer["village"],
        "crop": risk["crop_hi"], "stage": risk["stage_hi"],
        "risk_level": LEVEL_HI[risk["level"]], "risk_score_0_100": risk["score"],
        "coldest_time": hour_hi(c["time"]),
        "coldest_crop_temp_c": c["canopy_c"], "coldest_air_temp_c": c["air_c"],
        "crop_damage_limit_c": risk["critical_c"],
        "recommended_actions": action_lines(risk),
    }


def bedrock_answer(question: str, farmer: dict, risk: dict, outlook: list | None = None) -> str:
    import boto3

    client = boto3.client("bedrock-runtime", region_name=os.environ.get("PAALA_BEDROCK_REGION", "us-east-1"))
    resp = client.converse(
        modelId=os.environ.get("PAALA_BEDROCK_MODEL", "amazon.nova-lite-v1:0"),
        messages=[{"role": "user", "content": [{"text": PROMPT.format(
            facts=json.dumps(_facts(farmer, risk, outlook), ensure_ascii=False), question=question)}]}],
        inferenceConfig={"maxTokens": 300, "temperature": 0.3},
    )
    return resp["output"]["message"]["content"][0]["text"].strip()


def _has(q: str, *words: str) -> bool:
    return any(w in q for w in words)


def _outlook_answer(name: str, outlook: list) -> str:
    risky = [n for n in outlook[1:] if n["level"] in ("SEVERE", "WARNING")]
    parts = [f"{night_hi(n['night'])}: {LEVEL_HI[n['level']]}, फसल के पास लगभग {deg(n['coldest_c'])}"
             for n in outlook[1:4]]
    head = (f"{name}, आगे {len(risky)} रातों में पाले का खतरा है। " if risky
            else f"{name}, आने वाली रातों में पाले का बड़ा खतरा नहीं दिख रहा। ")
    return head + "। ".join(parts) + "। हर शाम 5 बजे Paala फिर से जांच कर संदेश भेजेगा।"


def _growth_answer(name: str, risk: dict) -> str:
    g = risk.get("growth") or {}
    if not g.get("auto"):
        return f"{name}, आपकी {of_hi(risk['crop_hi'])} की फसल अभी {of_hi(risk['stage_hi'])} की अवस्था में है।"
    text = (f"{name}, बुवाई को {g['days_after_sowing']} दिन हुए हैं। आपकी {of_hi(risk['crop_hi'])} की फसल "
            f"अभी {of_hi(risk['stage_hi'])} की अवस्था में है, जिसमें {deg(risk['critical_c'])} से नीचे नुकसान होता है।")
    if g.get("next_stage_hi"):
        text += f" लगभग {g['next_stage_in_days']} दिन बाद {g['next_stage_hi']} शुरू होगा।"
    return text


def rule_answer(question: str, farmer: dict, risk: dict, outlook: list | None = None) -> str:
    q = question.lower()
    words = set(re.split(r"[\s?,.!।]+", q))
    c, lvl = risk["coldest"], risk["level"]
    acts = action_keys(risk)
    name = f"{farmer['name']} जी"
    at_risk = lvl in ("SEVERE", "WARNING")

    if outlook and (words & {"कल", "परसों", "kal", "tomorrow"} or
                    _has(q, "अगले", "अगली", "आने वाले", "आने वाली", "हफ्ते", "next", "week", "agle")):
        return _outlook_answer(name, outlook)
    if _has(q, "अवस्था", "स्टेज", "stage", "कितने दिन", "बुवाई", "फूल कब", "avastha"):
        return _growth_answer(name, risk)
    if _has(q, "तापमान", "डिग्री", "temperature", "temp", "tapman"):
        return (f"{name}, आज रात हवा का सबसे कम तापमान लगभग {deg(c['air_c'])} रहेगा, पर साफ आसमान "
                f"और शांत हवा में फसल के पास यह लगभग {deg(c['canopy_c'])} तक जा सकता है "
                f"({hour_hi(c['time'])} के आसपास)।")
    if _has(q, "सिंचाई", "पानी", "irrigat", "water", "sinchai", "pani"):
        if "irrigate" in acts:
            return f"{name}, हाँ। {ACTIONS_HI['irrigate']} भारी पानी न दें, बस हल्की सिंचाई काफी है।"
        if lvl == "WATCH":
            return f"{name}, आज खतरा कम है। खेत सूखा हो तो ही हल्की सिंचाई करें।"
        return f"{name}, आज रात पाले के लिए सिंचाई की ज़रूरत नहीं है।"
    if _has(q, "धुआं", "धुंआ", "धुआँ", "smoke", "dhua"):
        if "smoke" in acts:
            return f"{name}, {action_text('smoke', risk)} सबसे ठंडा समय {hour_hi(c['time'])} के आसपास है।"
        if at_risk:
            return (f"{name}, आज रात बादल या कोहरा है, इसलिए धुएं से फायदा नहीं होगा। "
                    f"{ACTIONS_HI['irrigate']}")
        return f"{name}, आज रात धुआं करने की ज़रूरत नहीं है।"
    if _has(q, "कब", "समय", "टाइम", "time", "when", "kab"):
        return (f"{name}, सबसे ज़्यादा ठंड {hour_hi(c['time'])} के आसपास होगी, जब फसल के पास "
                f"तापमान लगभग {deg(c['canopy_c'])} रहेगा।")
    if _has(q, "नुकसान", "खराब", "बचे", "damage", "loss", "nuksan"):
        if at_risk:
            return (f"{name}, आपकी {of_hi(risk['crop_hi'])} की फसल {deg(risk['critical_c'])} से नीचे खराब होने लगती है, "
                    f"और आज रात तापमान लगभग {deg(c['canopy_c'])} तक जा सकता है। "
                    f"{action_text(acts[0], risk)}")
        return f"{name}, आज रात नुकसान की संभावना कम है। तापमान फसल की सीमा से ऊपर रहेगा।"
    if _has(q, "ढक", "cover", "पॉलीथीन", "पुआल", "dhak"):
        if "cover" in acts:
            return f"{name}, हाँ। {ACTIONS_HI['cover']}"
        if at_risk:
            return (f"{name}, पूरे खेत को ढकना व्यावहारिक नहीं है। "
                    f"{ACTIONS_HI['irrigate']}")
        return f"{name}, आज रात ढकने की ज़रूरत नहीं है।"
    if _has(q, "पाला", "ठंड", "खतरा", "frost", "cold", "risk", "pala", "thand"):
        if lvl == "SAFE":
            return f"{name}, आज रात पाले का खतरा नहीं है। निश्चिंत रहें।"
        return (f"{name}, आज रात {LEVEL_HI[lvl]} है। {hour_hi(c['time'])} के आसपास फसल के पास "
                f"तापमान लगभग {deg(c['canopy_c'])} हो सकता है। " + " ".join(action_text(a, risk) for a in acts))
    return (f"{name}, मैं पाले, ठंड, आने वाली रातों और आपकी फसल की अवस्था के बारे में बता सकता हूं। "
            f"जैसे पूछें: 'कल रात पाला पड़ेगा?' या 'क्या आज सिंचाई करूं?'। दूसरे सवालों के लिए "
            f"किसान कॉल सेंटर 1800-180-1551 (मुफ़्त) या अपने कृषि विज्ञान केंद्र से संपर्क करें।")


def answer(question: str, farmer: dict, risk: dict, outlook: list | None = None) -> dict:
    question = (question or "").strip()[:500]
    if not question:
        raise ValueError("empty question")
    if os.environ.get("PAALA_USE_BEDROCK") == "1":
        try:
            return {"text": bedrock_answer(question, farmer, risk, outlook), "source": "bedrock"}
        except Exception as e:
            print(f"bedrock fallback: {e}")
    return {"text": rule_answer(question, farmer, risk, outlook), "source": "rules"}
