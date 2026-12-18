"""AWS Lambda entry points.

nightly_scan  - EventBridge, 5 PM IST daily: scan every field, voice the advice
                with Polly, store it in S3, publish via SNS, log to DynamoDB.
api           - API Gateway (HTTP API) for the dashboard:
                GET /alerts, GET /status, POST /transcribe (Amazon Transcribe, hi-IN),
                POST /ask (answer voiced with Polly), plus the routes in paala/api.py
"""

import base64
import hashlib
from concurrent.futures import ThreadPoolExecutor
import uuid

import json
import os
import time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import boto3
from botocore.config import Config

import telegram as tg
import whatsapp as wa
from paala.advice import LEVEL_HI, deg, hour_hi
from paala.api import route, share_text
from paala.ask import answer
from paala.speech import ssml_hi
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


def polly_hi(text: str, fmt: str) -> bytes:
    """Kajal (Hindi, neural), reading the spoken version of the message (see paala/speech.py)."""
    return polly.synthesize_speech(Text=ssml_hi(text), TextType="ssml", OutputFormat=fmt, VoiceId="Kajal",
                                   Engine="neural", LanguageCode="hi-IN")["AudioStream"].read()


def voice(text: str, key: str) -> str:
    """Synthesize Hindi speech with Polly and store it in S3. Returns the S3 key."""
    s3.put_object(Bucket=AUDIO_BUCKET, Key=key, Body=polly_hi(text, "mp3"), ContentType="audio/mpeg")
    return key


def polly_ogg(text: str) -> bytes:
    """Polly OGG/Opus: the format WhatsApp and Telegram play as a voice note."""
    return polly_hi(text, "ogg_opus")


def voice_note(text: str, key: str) -> str:
    s3.put_object(Bucket=AUDIO_BUCKET, Key=key, Body=polly_ogg(text), ContentType="audio/ogg")
    return key


def advice_audio(text: str) -> str:
    """Polly voice for any message, cached in S3 by its text, as a fresh link."""
    key = f"advice/v2/{hashlib.sha1(text.encode('utf-8')).hexdigest()}.mp3"
    try:
        s3.head_object(Bucket=AUDIO_BUCKET, Key=key)
    except Exception:
        voice(text, key)
    return presign(key)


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
    sent, errors, daily = 0, 0, 0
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
        else:
            alert["telegram"] = telegram_daily(farmer, r)
            daily += alert["telegram"].startswith("sent")
        ALERTS.put_item(Item=_to_ddb(alert))
    summary = {"night": night_key, "scanned": len(results), "alerts_sent": sent, "daily_sent": daily,
               "errors": errors}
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
            msg = share_text(r, SITE_URL, parse_night(alert["night"]))
            # farmer_id attribute: a farmer's own email subscription only receives their alerts
            sns.publish(TopicArn=TOPIC_ARN, Subject=f"Paala: {risk['level']} frost alert - {fid}",
                        Message=msg, MessageAttributes={
                            "farmer_id": {"DataType": "String", "StringValue": fid}})
            went = 1
        except Exception as e:
            print(f"sns failed {fid}: {e}")
    alert["whatsapp"] = whatsapp_alert(farmer, r, alert)
    alert["telegram"] = telegram_alert(farmer, r)
    return 1 if went or alert["whatsapp"] in ("voice", "template") or alert["telegram"].startswith("sent") else 0


def template_params(farmer: dict, risk: dict) -> list[str]:
    """Variables of the approved 'paala_frost_alert' template, in order {{1}}..{{5}}."""
    c = risk["coldest"]
    return [farmer["name"], LEVEL_HI[risk["level"]], farmer["village"], hour_hi(c["time"]), str(round(c["canopy_c"]))]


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
    # Every Listen button plays Amazon Polly, voiced from the message text (cached by text),
    # so the dashboard always uses the current, clearer spoken version.
    # One field: always. The whole list: only fields with a warning, to keep /scan fast.
    todo = [r for r in results if "advice" in r and not r.get("audio_url") and
            (len(results) == 1 or r["risk"]["level"] in ("SEVERE", "WARNING"))]

    def add_voice(r):
        try:
            r["audio_url"] = advice_audio(r["advice"]["text"])
        except Exception as e:  # the browser voice is the fallback
            print(f"polly on demand failed {r.get('farmer_id')}: {e}")
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(add_voice, todo))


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


# ---------- Telegram: automatic voice alerts and a question bot ----------
# Telegram allows at most 64 bytes of button data, and Devanagari takes 3 bytes a letter,
# so the buttons carry a short code and the question text lives here.
QUESTIONS = {"frost": "कल रात पाला पड़ेगा?", "water": "क्या आज रात सिंचाई करूं?",
             "temp": "आज रात तापमान कितना जाएगा?", "stage": "फसल की अवस्था क्या है?"}
QUICK = [("❄️ कल रात पाला?", "q:frost"), ("💧 सिंचाई करूं?", "q:water"),
         ("🌡️ कितनी ठंड होगी?", "q:temp"), ("🌱 फसल की अवस्था", "q:stage")]


DEMO_BUTTON = [("🌾 डेमो खेत से जुड़ें (रामेश्वर, हिसार)", "link:f003")]


def tg_send_voice_message(chat_id, text: str, title: str = "") -> None:
    """Full text, then the same words as a Polly voice note with the question buttons."""
    tg.send_text(chat_id, (title + "\n\n" if title else "") + text)
    try:
        tg.send_voice(chat_id, polly_ogg(text), caption="🔊 सुनें", buttons=QUICK)
    except Exception as e:
        print(f"telegram voice failed: {e}")
        tg.send_text(chat_id, "कोई और सवाल? नीचे बटन दबाएं या लिखकर भेजें।", buttons=QUICK)


def alert_title(farmer: dict, risk: dict) -> str:
    icon = {"SEVERE": "🔴", "WARNING": "🟠", "WATCH": "🟡", "SAFE": "🟢"}.get(risk["level"], "")
    return f"{icon} {LEVEL_HI.get(risk['level'], 'पाला जांच')} · {farmer['village']}"


def telegram_alert(farmer: dict, r: dict) -> str:
    chats = farmer.get("tg_chats") or []
    if not chats:
        return "not connected"
    if not tg.configured():
        return "not configured"
    sent = 0
    for chat in chats:
        try:
            tg_send_voice_message(chat, r["advice"]["text"], alert_title(farmer, r["risk"]))
            sent += 1
        except Exception as e:
            print(f"telegram failed {farmer['farmer_id']} chat {chat}: {e}")
    return f"sent to {sent}" if sent else "failed"


def daily_line(farmer: dict, risk: dict) -> str:
    """The short evening message on nights without a frost warning."""
    c = risk["coldest"]
    low = f"फसल के पास सबसे कम लगभग {deg(c['canopy_c'])} ({hour_hi(c['time'])})"
    if risk["level"] == "WATCH":
        return (f"🟡 {farmer['name']} जी, आज रात {farmer['village']} में पाले की हल्की संभावना है। {low}। "
                "अभी कुछ करने की ज़रूरत नहीं, पर कल शाम 5 बजे फिर बताएंगे।")
    return (f"🟢 {farmer['name']} जी, आज रात {farmer['village']} में पाले का खतरा नहीं। {low}। "
            "कल शाम 5 बजे फिर जांच कर बताएंगे।")


def telegram_daily(farmer: dict, r: dict) -> str:
    """Every connected farmer hears from Paala each evening, even on a safe night (text only)."""
    chats = farmer.get("tg_chats") or []
    if not chats:
        return "not connected"
    if not tg.configured():
        return "not configured"
    sent = 0
    for chat in chats:
        try:
            tg.send_text(chat, daily_line(farmer, r["risk"]), buttons=QUICK)
            sent += 1
        except Exception as e:
            print(f"telegram daily failed {farmer['farmer_id']} chat {chat}: {e}")
    return f"sent daily to {sent}" if sent else "failed"


def _farmer_by_chat(chat_id) -> dict | None:
    chat = str(chat_id)
    return next((f for f in _from_ddb(FIELDS.scan()["Items"]) if chat in (f.get("tg_chats") or [])), None)


def _link_chat(farmer_id: str, chat_id) -> dict | None:
    """Attach this chat to one field (and detach it from any other)."""
    chat, linked = str(chat_id), None
    for f in _from_ddb(FIELDS.scan()["Items"]):
        chats = [c for c in (f.get("tg_chats") or []) if c != chat]
        if f["farmer_id"] == farmer_id:
            chats.append(chat)
            linked = f
        elif chats == (f.get("tg_chats") or []):
            continue
        FIELDS.update_item(Key={"farmer_id": f["farmer_id"]}, UpdateExpression="SET tg_chats = :c",
                           ExpressionAttributeValues={":c": chats})
    return linked


def handle_telegram(u: dict) -> None:
    chat = u["chat_id"]
    if u["kind"] == "start":
        farmer = _link_chat(u["arg"], chat) if u["arg"] else None
        if farmer is None:
            tg.send_text(chat, "नमस्ते! मैं Paala हूं: पाले की चेतावनी, आपकी फसल के हिसाब से।\n\n"
                               "अपने खेत से जुड़ने के लिए अपने FPO या कृषि विज्ञान केंद्र से मिला Paala लिंक खोलें, "
                               "या डेमो खेत से जुड़ने के लिए नीचे बटन दबाएं।\n\nमदद: किसान कॉल सेंटर 1800-180-1551 (मुफ़्त)",
                         buttons=DEMO_BUTTON)
            return
        tg.send_text(chat, f"नमस्ते {farmer['name']} जी! 🙏 आप Paala से जुड़ गए।\n"
                           f"अब {farmer['village']} के आपके खेत के लिए हर शाम 5 बजे पाले की जानकारी यहीं "
                           "आवाज़ में आएगी। कोई भी सवाल लिखकर, बोलकर या बटन दबाकर पूछें।\n\n"
                           "पिछली सर्दी की पाले वाली रात (11 जनवरी) का संदेश देखना हो तो /demo भेजें।")
        u = {**u, "kind": "text", "text": "नमस्ते"}
    else:
        farmer = _farmer_by_chat(chat)
    if farmer is None:
        if u["kind"] == "button" and u["data"].startswith("link:"):
            tg.answer_callback(u["callback_id"])
            return handle_telegram({**u, "kind": "start", "arg": u["data"][5:]})
        tg.send_text(chat, "यह चैट अभी किसी खेत से नहीं जुड़ी है। अपने FPO/KVK से मिला Paala लिंक खोलें, "
                           "या डेमो खेत से जुड़ने के लिए नीचे बटन दबाएं।", buttons=DEMO_BUTTON)
        return
    tg.send_typing(chat)
    question = ""
    if u["kind"] == "button":
        tg.answer_callback(u["callback_id"])
        code = u["data"][2:] if u["data"].startswith("q:") else ""
        question = QUESTIONS.get(code, code)  # older messages carry the question itself
    elif u["kind"] == "text":
        question = u["text"]
    elif u["kind"] == "voice":
        try:
            question = transcribe_bytes(tg.download_file(u["file_id"]), "ogg")
        except Exception as e:
            print(f"telegram voice question not transcribed: {e}")
            tg.send_text(chat, f"{farmer['name']} जी, अभी आवाज़ वाला सवाल समझ नहीं पा रहा। "
                               "कृपया लिखकर भेजें या नीचे बटन दबाएं।", buttons=QUICK)
            return
    night = parse_night("demo") if question.strip().lower() in ("/demo", "demo", "डेमो") else None
    r = scan_field(farmer, night)
    if "error" in r:
        tg.send_text(chat, "माफ़ कीजिए, अभी मौसम की जानकारी नहीं मिल पाई। थोड़ी देर बाद फिर पूछें।")
        return
    if night is not None or not question or question.lower().strip("!. ") in GREETINGS or question == "/status":
        title = alert_title(farmer, r["risk"]) + (" · 11 जनवरी की रात (डेमो)" if night else " · आज रात")
        tg_send_voice_message(chat, r["advice"]["text"], title)
        return
    try:
        ahead = outlook(farmer, None)
    except Exception:
        ahead = None
    tg_send_voice_message(chat, answer(question, farmer, r["risk"], ahead)["text"])


def telegram_webhook(event):
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    if not tg.secret_ok(headers.get("x-telegram-bot-api-secret-token")):
        return _resp(403, {"error": "forbidden"})
    raw = event.get("body") or "{}"
    raw = base64.b64decode(raw).decode("utf-8") if event.get("isBase64Encoded") else raw
    u = tg.parse(json.loads(raw))
    if u:
        try:
            handle_telegram(u)
        except Exception as e:  # always 200, or Telegram keeps retrying
            print(f"telegram update failed: {e}")
    return _resp(200, {"ok": True})


def telegram_send_now(body: dict):
    """Dashboard button: run the check for one field and send its Telegram voice alert now."""
    farmer = next((f for f in _from_ddb(FIELDS.scan()["Items"]) if f["farmer_id"] == body.get("farmer_id")), None)
    if farmer is None:
        return _resp(404, {"error": "unknown farmer"})
    if not tg.configured():
        return _resp(503, {"error": "Telegram is not set up yet"})
    if not farmer.get("tg_chats"):
        return _resp(400, {"error": "the farmer hasn't connected Telegram yet"})
    r = scan_field(farmer, parse_night(body.get("night")))
    if "error" in r:
        return _resp(502, {"error": r["error"]})
    status = telegram_alert(farmer, r)
    return _resp(200 if status.startswith("sent") else 502, {"telegram": status})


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
    if path == "/telegram" and method == "POST":
        return telegram_webhook(event)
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
        return _resp(200, {**ai_status(), "whatsapp": wa.configured(),
                           "telegram": tg.username() if tg.configured() else None})
    if path == "/whatsapp/send":
        return whatsapp_send_now(body or {})
    if path == "/telegram/send":
        return telegram_send_now(body or {})
    if path == "/alerts":
        items = _from_ddb(ALERTS.scan()["Items"])
        return _resp(200, sorted(items, key=lambda a: a["ts"], reverse=True)[:100])
    if path == "/transcribe":
        try:
            return _resp(200, {"text": transcribe_audio(body or {})})
        except (KeyError, ValueError) as e:
            return _resp(400, {"error": str(e)})
        except Exception as e:  # details go to the logs, not to the visitor
            print(f"transcribe failed: {e}")
            return _resp(502, {"error": "voice input is not available right now"})

    status, out = route(path, q, lambda: _from_ddb(FIELDS.scan()["Items"]), body,
                        save_field=lambda f: FIELDS.put_item(Item=_to_ddb(f)),
                        on_email=subscribe_email, decorate=_safe_attach, site_url=SITE_URL,
                        delete_field=lambda fid: FIELDS.delete_item(Key={"farmer_id": fid}))
    if path == "/ask" and status == 200:
        try:
            out["answer"]["audio_url"] = presign(voice(out["answer"]["text"], f"answers/{uuid.uuid4().hex}.mp3"))
        except Exception as e:  # answer still works without audio
            print(f"polly failed: {e}")
    return _resp(status, out)
