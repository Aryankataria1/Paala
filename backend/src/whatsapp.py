"""WhatsApp client for Paala: Meta's WhatsApp Cloud API. Stdlib + boto3 (SSM) only.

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

import hashlib
import hmac
import json
import os
import time
import urllib.error
import urllib.request

import boto3

GRAPH = "https://graph.facebook.com/v22.0"
PHONE_NUMBER_ID = os.environ.get("WA_PHONE_NUMBER_ID", "")
if PHONE_NUMBER_ID == "off":  # deploy.ps1 without -WhatsApp
    PHONE_NUMBER_ID = ""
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


def configured() -> bool:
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
    return send(to, {"type": "text", "text": {"body": body[:4000], "preview_url": True}})


def send_voice(to: str, link: str) -> dict:
    """OGG/Opus from Polly shows as a voice note. Falls back to a plain audio message."""
    try:
        return send(to, {"type": "audio", "audio": {"link": link, "voice": True}})
    except RuntimeError as e:
        print(f"voice note rejected, retrying as audio: {e}")
        return send(to, {"type": "audio", "audio": {"link": link}})


def send_template(to: str, params: list[str], button_payload: str) -> dict:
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
    auth = {"Authorization": f"Bearer {secret('token')}"}
    with urllib.request.urlopen(urllib.request.Request(f"{GRAPH}/{media_id}", headers=auth), timeout=15) as r:
        meta = json.loads(r.read())
    with urllib.request.urlopen(urllib.request.Request(meta["url"], headers=auth), timeout=30) as r:
        return r.read(), meta.get("mime_type", "audio/ogg")
