"""AWS Lambda entry points.

nightly_scan  - EventBridge, 5 PM IST daily: scan every field, voice the advice
                with Polly, store it in S3, publish via SNS, log to DynamoDB.
api           - API Gateway (HTTP API) for the dashboard:
                GET /alerts, GET /status, POST /transcribe (Amazon Transcribe, hi-IN),
                POST /ask (answer voiced with Polly), plus the routes in paala/api.py
"""

import base64
import uuid

import json
import os
import time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import boto3
from botocore.config import Config

from paala.api import route, share_text
from paala.scan import parse_night, scan_all

ddb = boto3.resource("dynamodb")
FIELDS = ddb.Table(os.environ.get("FIELDS_TABLE", "paala-fields"))
ALERTS = ddb.Table(os.environ.get("ALERTS_TABLE", "paala-alerts"))
AUDIO_BUCKET = os.environ.get("AUDIO_BUCKET", "")
TOPIC_ARN = os.environ.get("ALERT_TOPIC_ARN", "")
SITE_URL = os.environ.get("PAALA_SITE_URL", "").rstrip("/")
IST = timezone(timedelta(hours=5, minutes=30))

polly = boto3.client("polly")
transcribe = boto3.client("transcribe")
REGION = os.environ.get("AWS_REGION", "ap-south-1")
# Regional endpoint + SigV4, so presigned links validate in ap-south-1.
s3 = boto3.client("s3", region_name=REGION, endpoint_url=f"https://s3.{REGION}.amazonaws.com",
                  config=Config(signature_version="s3v4"))
sns = boto3.client("sns")


def _to_ddb(obj):
    return json.loads(json.dumps(obj), parse_float=Decimal)


def _from_ddb(obj):
    return json.loads(json.dumps(obj, default=lambda d: float(d)))


def voice(text: str, key: str) -> str:
    """Synthesize Hindi speech with Polly and store it in S3. Returns the S3 key."""
    audio = polly.synthesize_speech(Text=text, OutputFormat="mp3", VoiceId="Kajal",
                                    Engine="neural", LanguageCode="hi-IN")
    s3.put_object(Bucket=AUDIO_BUCKET, Key=key, Body=audio["AudioStream"].read(),
                  ContentType="audio/mpeg")
    return key


def presign(key: str) -> str:
    """Fresh short-lived link, made on every request (Lambda role credentials are short-lived)."""
    return s3.generate_presigned_url("get_object", Params={"Bucket": AUDIO_BUCKET, "Key": key},
                                     ExpiresIn=3600)


def nightly_scan(event, context):
    """Scheduled run uses tonight. Invoke with {"night": "demo"} or {"night": "YYYY-MM-DD"} to replay."""
    night = parse_night((event or {}).get("night"))
    night_key = night_label(night)
    farmers = _from_ddb(FIELDS.scan()["Items"])
    results = scan_all(farmers, night)
    by_id = {f["farmer_id"]: f for f in farmers}
    sent, errors = 0, 0
    for r in results:
        if "error" in r:
            print(f"scan error {r['farmer_id']}: {r['error']}")
            errors += 1
            continue
        farmer, risk, advice = by_id[r["farmer_id"]], r["risk"], r["advice"]
        alert = {"farmer_id": farmer["farmer_id"], "ts": int(time.time()), "night": night_key,
                 "level": risk["level"], "risk": risk, "advice": advice,
                 "village": farmer["village"], "crop": farmer["crop"]}
        if risk["level"] in ("SEVERE", "WARNING"):
            try:
                alert["audio_key"] = voice(advice["text"], f"alerts/{farmer['farmer_id']}/{alert['ts']}.mp3")
            except Exception as e:  # the text alert still goes out
                print(f"polly failed {farmer['farmer_id']}: {e}")
            if TOPIC_ARN:
                try:
                    msg = share_text({**r, "audio_url": presign(alert["audio_key"]) if "audio_key" in alert else None},
                                     SITE_URL)
                    # farmer_id attribute: a farmer's own email subscription only receives their alerts
                    sns.publish(TopicArn=TOPIC_ARN, Subject=f"Paala: {risk['level']} frost alert - {farmer['farmer_id']}",
                                Message=msg, MessageAttributes={
                                    "farmer_id": {"DataType": "String", "StringValue": farmer["farmer_id"]}})
                    sent += 1
                except Exception as e:
                    print(f"sns failed {farmer['farmer_id']}: {e}")
        ALERTS.put_item(Item=_to_ddb(alert))
    summary = {"night": night_key, "scanned": len(results), "alerts_sent": sent, "errors": errors}
    print(json.dumps(summary))
    return summary


def night_label(night) -> str:
    return (night or datetime.now(IST).date()).isoformat()


def attach_sent_alerts(body: dict) -> dict:
    """Show the exact message (and Polly voice) that was sent for that night, when one exists."""
    key = body.get("night")
    attach_to(body.get("results", []), None if key in (None, "tonight") else date.fromisoformat(key))
    return body


def attach_to(results: list, night) -> None:
    key = night_label(night)
    latest = {}
    for a in _from_ddb(ALERTS.scan()["Items"]):
        if a.get("night") == key and a["ts"] > latest.get(a["farmer_id"], {}).get("ts", 0):
            latest[a["farmer_id"]] = a
    for r in results:
        a = latest.get(r.get("farmer_id"))
        if a and "advice" in r:
            r["advice"] = a["advice"]
            r["sent_at"] = a["ts"]
            if a.get("audio_key"):
                r["audio_url"] = presign(a["audio_key"])


def subscribe_email(field: dict) -> None:
    """Farmer's own email: an SNS subscription filtered to their farmer_id (they confirm it once)."""
    if not TOPIC_ARN:
        return
    try:
        sns.subscribe(TopicArn=TOPIC_ARN, Protocol="email", Endpoint=field["email"],
                      Attributes={"FilterPolicy": json.dumps({"farmer_id": [field["farmer_id"]]})})
    except Exception as e:
        print(f"subscribe failed {field['farmer_id']}: {e}")


def _safe_attach(results, night):
    try:
        attach_to(results, night)
    except Exception as e:  # dashboard still works with freshly generated advice
        print(f"attach alerts failed: {e}")


def _resp(status, body):
    return {"statusCode": status, "headers": {"Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*"}, "body": json.dumps(body, ensure_ascii=False)}


def transcribe_audio(body: dict) -> str:
    """Hindi speech -> text with Amazon Transcribe (batch job on a short clip)."""
    fmt = body.get("format", "webm")
    if fmt not in ("webm", "ogg", "wav", "mp3", "mp4", "m4a", "flac"):
        raise ValueError("unsupported audio format")
    audio = base64.b64decode(body["audio_b64"])
    if len(audio) > 3 * 1024 * 1024:
        raise ValueError("audio too long")
    job = f"paala-{uuid.uuid4().hex}"
    key = f"questions/{job}.{fmt}"
    s3.put_object(Bucket=AUDIO_BUCKET, Key=key, Body=audio)
    transcribe.start_transcription_job(
        TranscriptionJobName=job, LanguageCode="hi-IN", MediaFormat=fmt,
        Media={"MediaFileUri": f"s3://{AUDIO_BUCKET}/{key}"},
        OutputBucketName=AUDIO_BUCKET, OutputKey=f"transcripts/{job}.json")
    deadline = time.time() + 24
    while time.time() < deadline:
        status = transcribe.get_transcription_job(TranscriptionJobName=job)[
            "TranscriptionJob"]["TranscriptionJobStatus"]
        if status == "COMPLETED":
            out = s3.get_object(Bucket=AUDIO_BUCKET, Key=f"transcripts/{job}.json")
            return json.loads(out["Body"].read())["results"]["transcripts"][0]["transcript"]
        if status == "FAILED":
            raise RuntimeError("transcription failed")
        time.sleep(1.5)
    raise TimeoutError("transcription timed out")


_status_cache = {"at": 0.0, "value": None}


def ai_status() -> dict:
    """Which AWS AI services this account can use right now (cached 10 min).
    New accounts can have Transcribe/Bedrock switched on days after the rest."""
    if _status_cache["value"] and time.time() - _status_cache["at"] < 600:
        return _status_cache["value"]
    try:
        transcribe.list_transcription_jobs(MaxResults=1)
        ok = True
    except Exception as e:
        print(f"transcribe unavailable: {e}")
        ok = False
    _status_cache.update(at=time.time(), value={"transcribe": ok})
    return _status_cache["value"]


def api(event, context):
    path = event.get("rawPath", "")
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    q = event.get("queryStringParameters") or {}
    body = None
    if method == "POST":
        raw = event.get("body") or "{}"
        if event.get("isBase64Encoded"):
            raw = base64.b64decode(raw).decode("utf-8")
        try:
            body = json.loads(raw)
        except json.JSONDecodeError:
            return _resp(400, {"error": "invalid JSON"})

    if path == "/status":
        return _resp(200, ai_status())
    if path == "/alerts":
        items = _from_ddb(ALERTS.scan()["Items"])
        return _resp(200, sorted(items, key=lambda a: a["ts"], reverse=True)[:100])
    if path == "/transcribe":
        try:
            return _resp(200, {"text": transcribe_audio(body or {})})
        except (KeyError, ValueError) as e:
            return _resp(400, {"error": str(e)})
        except Exception as e:
            return _resp(502, {"error": str(e)})

    status, out = route(path, q, lambda: _from_ddb(FIELDS.scan()["Items"]), body,
                        save_field=lambda f: FIELDS.put_item(Item=_to_ddb(f)),
                        on_email=subscribe_email, decorate=_safe_attach, site_url=SITE_URL)
    if path == "/ask" and status == 200:
        try:
            out["answer"]["audio_url"] = presign(voice(out["answer"]["text"], f"answers/{uuid.uuid4().hex}.mp3"))
        except Exception as e:  # answer still works without audio
            print(f"polly failed: {e}")
    return _resp(status, out)
