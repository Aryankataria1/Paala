"""AWS Lambda entry points.

nightly_scan  - EventBridge, 5 PM IST daily: scan every field, voice the advice
                with Polly, store it in S3, publish via SNS, log to DynamoDB.
api           - API Gateway (HTTP API) for the dashboard:
                GET /alerts, GET /status, POST /transcribe (Amazon Transcribe, hi-IN),
                POST /ask (answer voiced with Polly), plus the routes in paala/api.py
"""

import base64
import urllib.parse
import uuid

import json
import os
import time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import boto3
from botocore.config import Config

import whatsapp as wa
from paala.advice import LEVEL_HI, hour_hi
from paala.api import route, share_text
from paala.ask import answer
from paala.scan import outlook, parse_night, scan_all, scan_field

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


def voice_note(text: str, key: str) -> str:
    """Polly OGG/Opus: the format WhatsApp shows as a voice note."""
    audio = polly.synthesize_speech(Text=text, OutputFormat="ogg_opus", VoiceId="Kajal",
                                    Engine="neural", LanguageCode="hi-IN")
    s3.put_object(Bucket=AUDIO_BUCKET, Key=key, Body=audio["AudioStream"].read(), ContentType="audio/ogg")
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
            sent += deliver(farmer, r, alert)
        ALERTS.put_item(Item=_to_ddb(alert))
    summary = {"night": night_key, "scanned": len(results), "alerts_sent": sent, "errors": errors}
    print(json.dumps(summary))
    return summary


def deliver(farmer: dict, r: dict, alert: dict) -> int:
    """Voice + email (SNS) + WhatsApp for one at-risk field. Returns 1 if anything went out."""
    risk, advice, fid = r["risk"], r["advice"], farmer["farmer_id"]
    went = 0
    try:
        alert["audio_key"] = voice(advice["text"], f"alerts/{fid}/{alert['ts']}.mp3")
    except Exception as e:  # the text alert still goes out
        print(f"polly failed {fid}: {e}")
    if TOPIC_ARN:
        try:
            msg = share_text({**r, "audio_url": presign(alert["audio_key"]) if "audio_key" in alert else None},
                             SITE_URL)
            # farmer_id attribute: a farmer's own email subscription only receives their alerts
            sns.publish(TopicArn=TOPIC_ARN, Subject=f"Paala: {risk['level']} frost alert - {fid}",
                        Message=msg, MessageAttributes={
                            "farmer_id": {"DataType": "String", "StringValue": fid}})
            went = 1
        except Exception as e:
            print(f"sns failed {fid}: {e}")
    alert["whatsapp"] = whatsapp_alert(farmer, r, alert)
    return 1 if went or alert["whatsapp"] in ("voice", "template") else 0


def template_params(farmer: dict, risk: dict) -> list[str]:
    """Variables of the approved 'paala_frost_alert' template, in order {{1}}..{{5}}."""
    c = risk["coldest"]
    return [farmer["name"], LEVEL_HI[risk["level"]], farmer["village"], hour_hi(c["time"]), f"{c['canopy_c']:.0f}"]


def whatsapp_alert(farmer: dict, r: dict, alert: dict) -> str:
    """Inside the 24 h window: voice note + text. Outside: template with a 'सुनें' button."""
    if not farmer.get("phone"):
        return "no number"
    if not wa.configured():
        return "not configured"
    fid = farmer["farmer_id"]
    try:
        if wa.in_window(farmer):
            send_voice_alert(farmer["phone"], fid, r["advice"]["text"], alert["ts"])
            return "voice"
        wa.send_template(farmer["phone"], template_params(farmer, r["risk"]), f"listen:{fid}:{alert['ts']}")
        return "template"
    except Exception as e:
        print(f"whatsapp failed {fid}: {e}")
        return f"failed: {str(e)[:200]}"


def send_voice_alert(phone: str, fid: str, text: str, ts) -> None:
    key = voice_note(text, f"wa/{fid}/{ts}.ogg")
    page = f"\n\n❓ सवाल पूछें: {SITE_URL}/farmer.html?id={fid}" if SITE_URL else ""
    wa.send_text(phone, text + page + "\n\nकोई भी सवाल यहीं लिखकर या बोलकर भेजें।")
    wa.send_voice(phone, presign(key))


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
    return transcribe_bytes(base64.b64decode(body["audio_b64"]), fmt)


def transcribe_bytes(audio: bytes, fmt: str) -> str:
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


# ---------- WhatsApp: webhook (farmer replies) and "send now" ----------
GREETINGS = {"hi", "hello", "hey", "start", "join", "नमस्ते", "नमस्कार", "हेलो", "हाय", "राम राम", "सत श्री अकाल"}


def _farmer_by_phone(wa_from: str) -> dict | None:
    want = "+" + wa_from.lstrip("+")
    return next((f for f in _from_ddb(FIELDS.scan()["Items"]) if f.get("phone") == want), None)


def handle_whatsapp_message(m: dict) -> None:
    farmer = _farmer_by_phone(m["from"])
    if farmer is None:
        wa.send_text(m["from"], "नमस्ते! यह नंबर अभी Paala में पंजीकृत नहीं है। अपने FPO या कृषि विज्ञान केंद्र "
                                "से अपना खेत Paala में जुड़वाएं। मदद के लिए किसान कॉल सेंटर: 1800-180-1551 (मुफ़्त)।")
        return
    fid = farmer["farmer_id"]
    if m.get("id") and m["id"] == farmer.get("wa_last_msg"):
        return  # Meta retried a message we already answered
    FIELDS.update_item(Key={"farmer_id": fid}, UpdateExpression="SET wa_last_in = :t, wa_last_msg = :m",
                       ExpressionAttributeValues={":t": int(time.time()), ":m": m.get("id") or ""})
    payload = m.get("payload") or ""
    if payload.startswith("listen:"):
        _, pid, ts = payload.split(":", 2)
        item = ALERTS.get_item(Key={"farmer_id": pid, "ts": int(ts)}).get("Item")
        if item:
            send_voice_alert(farmer["phone"], pid, _from_ddb(item)["advice"]["text"], ts)
            return
    question = (m.get("text") or "").strip()
    if m["type"] == "audio" and m.get("media_id"):
        try:
            data, mime = wa.download_media(m["media_id"])
            question = transcribe_bytes(data, "ogg" if "ogg" in mime else "mp4")
        except Exception as e:
            print(f"voice question not transcribed: {e}")
            wa.send_text(farmer["phone"], f"{farmer['name']} जी, अभी आवाज़ वाला सवाल समझ नहीं पा रहा। "
                                          "कृपया अपना सवाल लिखकर भेजें, जैसे: 'कल रात पाला पड़ेगा?'")
            return
    r = scan_field(farmer, None)
    if "error" in r:
        wa.send_text(farmer["phone"], "माफ़ कीजिए, अभी मौसम की जानकारी नहीं मिल पाई। थोड़ी देर बाद फिर पूछें।")
        return
    if not question or question.lower().strip("!. ") in GREETINGS:
        send_voice_alert(farmer["phone"], fid, r["advice"]["text"], int(time.time()))
        return
    try:
        ahead = outlook(farmer, None)
    except Exception:
        ahead = None
    reply = answer(question, farmer, r["risk"], ahead)["text"]
    send_voice_alert(farmer["phone"], fid, reply, int(time.time()))


def whatsapp_webhook(event, method: str, q: dict):
    if method == "GET":  # Meta's one-time handshake when the webhook is saved
        ok = q.get("hub.mode") == "subscribe" and q.get("hub.verify_token") and \
            q.get("hub.verify_token") == wa.secret("verify_token")
        return {"statusCode": 200 if ok else 403, "headers": {"Content-Type": "text/plain"},
                "body": q.get("hub.challenge", "") if ok else "forbidden"}
    raw = event.get("body") or ""
    raw = base64.b64decode(raw) if event.get("isBase64Encoded") else raw.encode("utf-8")
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    if not wa.verify_signature(raw, headers.get("x-hub-signature-256")):
        return _resp(401, {"error": "bad signature"})
    payload = json.loads(raw or b"{}")
    for st in wa.statuses(payload):  # delivery receipts; failures say why a message didn't arrive
        print(f"whatsapp status: {json.dumps(st, ensure_ascii=False)[:600]}")
    for m in wa.inbound(payload):
        try:
            handle_whatsapp_message(m)
        except Exception as e:  # always 200, or Meta keeps retrying
            print(f"whatsapp message failed: {e}")
    return _resp(200, {"ok": True})


def twilio_webhook(event):
    """Twilio posts incoming WhatsApp messages and delivery receipts as a form."""
    raw = event.get("body") or ""
    raw = base64.b64decode(raw).decode("utf-8") if event.get("isBase64Encoded") else raw
    form = {k: v[0] for k, v in urllib.parse.parse_qs(raw, keep_blank_values=True).items()}
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    url = f"https://{event.get('requestContext', {}).get('domainName', '')}{event.get('rawPath', '')}"
    if not wa.twilio_signature_ok(url, form, headers.get("x-twilio-signature")):
        print(f"twilio webhook: bad signature for {url}")
        return {"statusCode": 403, "body": "forbidden"}
    if form.get("MessageStatus") and not form.get("Body"):
        print(f"whatsapp status: {json.dumps({k: form.get(k) for k in ('MessageStatus', 'ErrorCode', 'ErrorMessage', 'To')})}")
    wa.start_twiml_reply()
    try:
        for m in wa.twilio_inbound(form):
            try:
                handle_whatsapp_message(m)
            except Exception as e:
                print(f"whatsapp message failed: {e}")
    finally:
        twiml = wa.finish_twiml_reply()
    return {"statusCode": 200, "headers": {"Content-Type": "text/xml; charset=utf-8"}, "body": twiml}


def whatsapp_send_now(body: dict):
    """Dashboard demo button: run the check for one field and send its WhatsApp alert now."""
    farmer = next((f for f in _from_ddb(FIELDS.scan()["Items"]) if f["farmer_id"] == body.get("farmer_id")), None)
    if farmer is None:
        return _resp(404, {"error": "unknown farmer"})
    if not farmer.get("phone"):
        return _resp(400, {"error": "add the farmer's WhatsApp number first"})
    if not wa.configured():
        return _resp(503, {"error": "WhatsApp is not set up yet (see docs/WHATSAPP_SETUP.md)"})
    night = parse_night(body.get("night"))
    r = scan_field(farmer, night)
    if "error" in r:
        return _resp(502, {"error": r["error"]})
    alert = {"farmer_id": farmer["farmer_id"], "ts": int(time.time()), "night": night_label(night),
             "level": r["risk"]["level"], "risk": r["risk"], "advice": r["advice"],
             "village": farmer["village"], "crop": farmer["crop"]}
    alert["whatsapp"] = whatsapp_alert(farmer, r, alert)
    ALERTS.put_item(Item=_to_ddb(alert))
    ok = alert["whatsapp"] in ("voice", "template")
    return _resp(200 if ok else 502, {"whatsapp": alert["whatsapp"]})


def api(event, context):
    path = event.get("rawPath", "")
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    q = event.get("queryStringParameters") or {}
    if path == "/whatsapp":  # raw body needed for the signature check
        return whatsapp_webhook(event, method, q)
    if path == "/whatsapp/twilio" and method == "POST":
        return twilio_webhook(event)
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
        return _resp(200, {**ai_status(), "whatsapp": wa.configured()})
    if path == "/whatsapp/send":
        return whatsapp_send_now(body or {})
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
