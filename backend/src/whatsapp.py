"""WhatsApp client for Paala: Meta's WhatsApp Cloud API, or Twilio's WhatsApp API
(sandbox or a Twilio sender). Stdlib + boto3 (SSM) only.

/paala/whatsapp/provider = "twilio" selects Twilio; otherwise Meta is used.
Twilio secrets: /paala/whatsapp/twilio_sid, twilio_token (SecureString), twilio_from
("whatsapp:+14155238886" for the sandbox).

Secrets live in AWS Systems Manager Parameter Store, never in code or env vars:
  /paala/whatsapp/token          SecureString  access token (system user token recommended)
  /paala/whatsapp/app_secret     SecureString  Meta app secret, to verify webhook signatures
  /paala/whatsapp/verify_token   String        shared secret for the webhook handshake

WhatsApp rule that shapes the design: a business may send free-form messages
(text, voice notes) only within 24 h of the user's last message. Outside that
window only an approved template can be sent, and templates cannot carry audio.
So: inside the window -> voice note + text; outside -> template with a "सुनें"
quick-reply button, and the tap (which opens the window) brings the voice note.
"""

import base64
import hashlib
import hmac
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

import boto3

GRAPH = "https://graph.facebook.com/v22.0"
PHONE_NUMBER_ID = os.environ.get("WA_PHONE_NUMBER_ID", "")
TEMPLATE = os.environ.get("WA_TEMPLATE", "paala_frost_alert")
TEMPLATE_LANG = os.environ.get("WA_TEMPLATE_LANG", "hi")
PARAM_PREFIX = os.environ.get("WA_PARAM_PREFIX", "/paala/whatsapp")
WINDOW_S = 23.5 * 3600  # stay safely inside Meta's 24 h customer-service window

_ssm = boto3.client("ssm")
_secrets: dict[str, tuple[float, str | None]] = {}


def secret(name: str) -> str | None:
    """Read a parameter (cached 5 min). None if it does not exist."""
    hit = _secrets.get(name)
    if hit and time.time() - hit[0] < 300:
        return hit[1]
    try:
        value = _ssm.get_parameter(Name=f"{PARAM_PREFIX}/{name}", WithDecryption=True)["Parameter"]["Value"]
    except Exception as e:
        print(f"ssm {name}: {type(e).__name__}")
        value = None
    _secrets[name] = (time.time(), value)
    return value


def provider() -> str:
    return "twilio" if (secret("provider") or "").strip().lower() == "twilio" else "meta"


def configured() -> bool:
    if provider() == "twilio":
        return bool(secret("twilio_sid") and secret("twilio_token") and secret("twilio_from"))
    return bool(PHONE_NUMBER_ID and secret("token"))


def wa_number(phone: str) -> str:
    """'+919876543210' -> '919876543210' (the format the Cloud API uses)."""
    return phone.lstrip("+")


def in_window(farmer: dict, now: float | None = None) -> bool:
    last = float(farmer.get("wa_last_in") or 0)
    return (now or time.time()) - last < WINDOW_S


def _post(path: str, payload: dict) -> dict:
    req = urllib.request.Request(
        f"{GRAPH}/{path}", data=json.dumps(payload, ensure_ascii=False).encode("utf-8"), method="POST",
        headers={"Authorization": f"Bearer {secret('token')}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            out = json.loads(r.read())
            print(f"whatsapp sent {payload.get('type')}: {out.get('messages', [{}])[0].get('id')}")
            return out
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:400]
        raise RuntimeError(f"WhatsApp API {e.code}: {detail}") from None


def send(to: str, message: dict) -> dict:
    return _post(f"{PHONE_NUMBER_ID}/messages",
                 {"messaging_product": "whatsapp", "recipient_type": "individual", "to": wa_number(to), **message})


def send_text(to: str, body: str) -> dict:
    if provider() == "twilio":
        return twilio_send(to, Body=body[:1500])
    return send(to, {"type": "text", "text": {"body": body[:4000], "preview_url": True}})


def send_voice(to: str, link: str) -> dict:
    """OGG/Opus from Polly shows as a voice note. Falls back to a plain audio message."""
    if provider() == "twilio":
        return twilio_send(to, MediaUrl=link)
    try:
        return send(to, {"type": "audio", "audio": {"link": link, "voice": True}})
    except RuntimeError as e:
        print(f"voice note rejected, retrying as audio: {e}")
        return send(to, {"type": "audio", "audio": {"link": link}})


def send_template(to: str, params: list[str], button_payload: str) -> dict:
    if provider() == "twilio":
        # The Twilio sandbox has no custom templates: outside the 24 h window nothing can be sent.
        raise RuntimeError("outside WhatsApp's 24-hour window: the farmer must message Paala first (sandbox)")
    return send(to, {"type": "template", "template": {
        "name": TEMPLATE, "language": {"code": TEMPLATE_LANG},
        "components": [
            {"type": "body", "parameters": [{"type": "text", "text": str(p)[:200]} for p in params]},
            {"type": "button", "sub_type": "quick_reply", "index": "0",
             "parameters": [{"type": "payload", "payload": button_payload}]},
        ]}})


def verify_signature(raw: bytes, header: str | None) -> bool:
    """X-Hub-Signature-256 check. Without an app secret stored, accept (and say so in logs)."""
    app_secret = secret("app_secret")
    if not app_secret:
        print("warning: /paala/whatsapp/app_secret not set; webhook signatures are not verified")
        return True
    expected = "sha256=" + hmac.new(app_secret.encode(), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header or "")


def inbound(body: dict) -> list[dict]:
    """Flatten a webhook payload into the messages users sent (status updates are ignored)."""
    out = []
    for entry in body.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            names = {c.get("wa_id"): c.get("profile", {}).get("name") for c in value.get("contacts", [])}
            for m in value.get("messages", []):
                msg = {"from": m.get("from", ""), "id": m.get("id"), "type": m.get("type"),
                       "name": names.get(m.get("from"))}
                if m.get("type") == "text":
                    msg["text"] = m["text"].get("body", "")
                elif m.get("type") == "button":
                    msg["payload"], msg["text"] = m["button"].get("payload", ""), m["button"].get("text", "")
                elif m.get("type") == "interactive":
                    reply = m["interactive"].get("button_reply") or m["interactive"].get("list_reply") or {}
                    msg["payload"], msg["text"] = reply.get("id", ""), reply.get("title", "")
                elif m.get("type") == "audio":
                    msg["media_id"] = m["audio"].get("id")
                out.append(msg)
    return out


def statuses(body: dict) -> list[dict]:
    """Delivery receipts (sent / delivered / read / failed, with error details)."""
    return [{"status": st.get("status"), "recipient": st.get("recipient_id"), "errors": st.get("errors")}
            for entry in body.get("entry", []) for change in entry.get("changes", [])
            for st in change.get("value", {}).get("statuses", [])]


def download_media(media_id: str) -> tuple[bytes, str]:
    """A farmer's voice message: look up its URL, then fetch the bytes (both need the token)."""
    if provider() == "twilio":  # media_id is Twilio's MediaUrl0
        req = urllib.request.Request(media_id, headers={"Authorization": _twilio_basic()})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read(), r.headers.get("Content-Type", "audio/ogg")
    auth = {"Authorization": f"Bearer {secret('token')}"}
    with urllib.request.urlopen(urllib.request.Request(f"{GRAPH}/{media_id}", headers=auth), timeout=15) as r:
        meta = json.loads(r.read())
    with urllib.request.urlopen(urllib.request.Request(meta["url"], headers=auth), timeout=30) as r:
        return r.read(), meta.get("mime_type", "audio/ogg")


# ---------- Twilio ----------
TWILIO_API = "https://api.twilio.com/2010-04-01"


def _twilio_basic() -> str:
    pair = f"{secret('twilio_sid')}:{secret('twilio_token')}".encode()
    return "Basic " + base64.b64encode(pair).decode()


# While answering a Twilio webhook, replies are collected here and returned as TwiML
# (a direct reply), which Twilio trial senders allow; API sends there need a template.
_twiml: list[dict] | None = None


def start_twiml_reply() -> None:
    global _twiml
    _twiml = []


def finish_twiml_reply() -> str:
    global _twiml
    from xml.sax.saxutils import escape
    msgs, _twiml = _twiml or [], None
    parts = []
    for m in msgs:
        inner = (f"<Body>{escape(m['Body'])}</Body>" if "Body" in m else "") + \
                (f"<Media>{escape(m['MediaUrl'])}</Media>" if "MediaUrl" in m else "")
        parts.append(f"<Message>{inner}</Message>")
    return f'<?xml version="1.0" encoding="UTF-8"?><Response>{"".join(parts)}</Response>'


def twilio_send(to: str, **fields) -> dict:
    if _twiml is not None:
        _twiml.append(fields)
        print(f"whatsapp reply via twilio twiml ({'media' if 'MediaUrl' in fields else 'text'})")
        return {"sid": None, "status": "twiml"}
    form = {"From": secret("twilio_from"), "To": f"whatsapp:+{wa_number(to)}", **fields}
    if secret("twilio_status_url"):  # delivery receipts come back to the webhook and are logged
        form["StatusCallback"] = secret("twilio_status_url")
    req = urllib.request.Request(
        f"{TWILIO_API}/Accounts/{secret('twilio_sid')}/Messages.json",
        data=urllib.parse.urlencode(form).encode(), method="POST",
        headers={"Authorization": _twilio_basic(), "Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            out = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Twilio API {e.code}: {e.read().decode('utf-8', 'replace')[:400]}") from None
    print(f"whatsapp sent via twilio ({'media' if 'MediaUrl' in fields else 'text'}): {out.get('sid')} {out.get('status')}")
    return out


def twilio_signature_ok(url: str, form: dict, header: str | None) -> bool:
    """X-Twilio-Signature: base64(HMAC-SHA1(auth token, url + sorted key/value pairs))."""
    token = secret("twilio_token")
    if not token:
        return False
    data = url + "".join(k + form[k] for k in sorted(form))
    expected = base64.b64encode(hmac.new(token.encode(), data.encode("utf-8"),
                                         hashlib.sha1).digest()).decode()
    return hmac.compare_digest(expected, header or "")


def twilio_inbound(form: dict) -> list[dict]:
    """A Twilio webhook form -> the same message shape as inbound() gives for Meta."""
    sender = form.get("From", "")
    if not sender.startswith("whatsapp:") or "MessageStatus" in form and "Body" not in form:
        return []
    msg = {"from": sender.split(":", 1)[1].lstrip("+"), "id": form.get("MessageSid"),
           "name": form.get("ProfileName"), "type": "text", "text": form.get("Body", "")}
    if form.get("ButtonPayload"):
        msg.update(type="button", payload=form["ButtonPayload"])
    elif int(form.get("NumMedia") or 0) and form.get("MediaContentType0", "").startswith("audio"):
        msg.update(type="audio", media_id=form.get("MediaUrl0"))
    return [msg]
