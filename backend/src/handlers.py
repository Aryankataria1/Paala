"""AWS Lambda entry points.

nightly_scan  - EventBridge, 5 PM IST daily: scan every field, voice the advice
                with Polly, store it in S3, publish via SNS, log to DynamoDB.
api           - API Gateway (HTTP API) for the dashboard:
                GET /fields, GET /alerts, GET /risk?lat=&lon=&crop=&stage=
"""

import json
import os
import time
from decimal import Decimal

import boto3

from paala.advice import make_advice
from paala.forecast import get_overnight
from paala.risk import assess
from paala.scan import scan_all

ddb = boto3.resource("dynamodb")
FIELDS = ddb.Table(os.environ.get("FIELDS_TABLE", "paala-fields"))
ALERTS = ddb.Table(os.environ.get("ALERTS_TABLE", "paala-alerts"))
AUDIO_BUCKET = os.environ.get("AUDIO_BUCKET", "")
TOPIC_ARN = os.environ.get("ALERT_TOPIC_ARN", "")

polly = boto3.client("polly")
s3 = boto3.client("s3")
sns = boto3.client("sns")


def _to_ddb(obj):
    return json.loads(json.dumps(obj), parse_float=Decimal)


def _from_ddb(obj):
    return json.loads(json.dumps(obj, default=lambda d: float(d)))


def voice(text: str, key: str) -> str:
    """Synthesize Hindi speech with Polly, store it in S3, return a 7-day link."""
    audio = polly.synthesize_speech(Text=text, OutputFormat="mp3", VoiceId="Kajal",
                                    Engine="neural", LanguageCode="hi-IN")
    s3.put_object(Bucket=AUDIO_BUCKET, Key=key, Body=audio["AudioStream"].read(),
                  ContentType="audio/mpeg")
    return s3.generate_presigned_url("get_object", Params={"Bucket": AUDIO_BUCKET, "Key": key},
                                     ExpiresIn=7 * 24 * 3600)


def nightly_scan(event, context):
    farmers = _from_ddb(FIELDS.scan()["Items"])
    results = scan_all(farmers)
    by_id = {f["farmer_id"]: f for f in farmers}
    sent = 0
    for r in results:
        if "error" in r:
            print(f"scan error {r['farmer_id']}: {r['error']}")
            continue
        farmer, risk, advice = by_id[r["farmer_id"]], r["risk"], r["advice"]
        alert = {"farmer_id": farmer["farmer_id"], "ts": int(time.time()),
                 "level": risk["level"], "risk": risk, "advice": advice,
                 "village": farmer["village"], "crop": farmer["crop"]}
        if risk["level"] in ("SEVERE", "WARNING"):
            alert["audio_url"] = voice(advice["text"], f"alerts/{farmer['farmer_id']}/{alert['ts']}.mp3")
            if TOPIC_ARN:
                sns.publish(TopicArn=TOPIC_ARN, Subject=f"Paala: {risk['level']} - {farmer['village']}",
                            Message=f"{advice['text']}\n\nसुनें: {alert['audio_url']}")
                sent += 1
        ALERTS.put_item(Item=_to_ddb(alert))
    return {"scanned": len(results), "alerts_sent": sent}


def _resp(status, body):
    return {"statusCode": status, "headers": {"Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*"}, "body": json.dumps(body, ensure_ascii=False)}


def api(event, context):
    path = event.get("rawPath", "")
    q = event.get("queryStringParameters") or {}
    try:
        if path == "/fields":
            return _resp(200, _from_ddb(FIELDS.scan()["Items"]))
        if path == "/alerts":
            items = _from_ddb(ALERTS.scan()["Items"])
            return _resp(200, sorted(items, key=lambda a: a["ts"], reverse=True)[:100])
        if path == "/risk":
            farmer = {"name": q.get("name", "किसान"), "village": q.get("village", "आपके गांव"),
                      "lat": float(q["lat"]), "lon": float(q["lon"]),
                      "crop": q["crop"], "stage": q["stage"]}
            risk = assess(get_overnight(farmer["lat"], farmer["lon"]), farmer["crop"], farmer["stage"])
            return _resp(200, {"risk": risk, "advice": make_advice(farmer, risk)})
        return _resp(404, {"error": "not found"})
    except (KeyError, ValueError) as e:
        return _resp(400, {"error": f"bad request: {e}"})
