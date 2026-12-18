"""Telegram Bot API client for Paala. Stdlib + boto3 (SSM) only.

Secrets in AWS Systems Manager Parameter Store:
  /paala/telegram/token     SecureString  bot token from @BotFather
  /paala/telegram/secret    SecureString  webhook secret (Telegram echoes it in a header)
  /paala/telegram/username  String        bot username, for t.me links

A farmer connects by opening t.me/<bot>?start=<farmer_id> and tapping Start; the
bot then stores their chat id on the field. Unlike WhatsApp there is no 24-hour
window: the 5 PM alert (text + Polly voice note) can always be sent.
"""

import hmac
import json
import os
import time
import urllib.error
import urllib.request
import uuid

import boto3

PARAM_PREFIX = os.environ.get("TG_PARAM_PREFIX", "/paala/telegram")
_ssm = boto3.client("ssm")
_cache: dict[str, tuple[float, str | None]] = {}


def secret(name: str) -> str | None:
    hit = _cache.get(name)
    if hit and time.time() - hit[0] < 300:
        return hit[1]
    try:
        value = _ssm.get_parameter(Name=f"{PARAM_PREFIX}/{name}", WithDecryption=True)["Parameter"]["Value"]
    except Exception as e:
        print(f"ssm telegram {name}: {type(e).__name__}")
        value = None
    _cache[name] = (time.time(), value)
    return value


def configured() -> bool:
    return bool(secret("token"))


def username() -> str | None:
    return secret("username")


def _url(method: str) -> str:
    return f"https://api.telegram.org/bot{secret('token')}/{method}"


def _call(method: str, payload: dict) -> dict:
    req = urllib.request.Request(_url(method), data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    return _open(req, method)


def _open(req, method: str) -> dict:
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            out = json.loads(r.read())
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:300]
        raise RuntimeError(f"Telegram {method} {e.code}: {detail}") from None
    if not out.get("ok"):
        raise RuntimeError(f"Telegram {method}: {out.get('description')}")
    print(f"telegram {method}: ok")
    return out["result"]


def keyboard(buttons: list[tuple[str, str]]) -> dict:
    """Inline buttons, two per row: [(label, callback_data), ...]."""
    rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
    return {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in row] for row in rows]}


def send_text(chat_id, text: str, buttons: list[tuple[str, str]] | None = None) -> dict:
    payload = {"chat_id": chat_id, "text": text[:4000], "disable_web_page_preview": True}
    if buttons:
        payload["reply_markup"] = keyboard(buttons)
    return _call("sendMessage", payload)


def send_voice(chat_id, ogg: bytes, caption: str = "", buttons: list[tuple[str, str]] | None = None) -> dict:
    """Polly OGG/Opus bytes, uploaded as a Telegram voice message (multipart, stdlib only)."""
    boundary = uuid.uuid4().hex
    fields = {"chat_id": str(chat_id)}
    if caption:
        fields["caption"] = caption[:1000]
    if buttons:
        fields["reply_markup"] = json.dumps(keyboard(buttons), ensure_ascii=False)
    body = b""
    for k, v in fields.items():
        body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n").encode("utf-8")
    body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"voice\"; filename=\"paala.ogg\"\r\n"
             "Content-Type: audio/ogg\r\n\r\n").encode() + ogg + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(_url("sendVoice"), data=body, method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    return _open(req, "sendVoice")


def answer_callback(callback_id: str) -> None:
    try:
        _call("answerCallbackQuery", {"callback_query_id": callback_id})
    except Exception as e:
        print(f"answerCallbackQuery: {e}")


def send_typing(chat_id, action: str = "record_voice") -> None:
    try:
        _call("sendChatAction", {"chat_id": chat_id, "action": action})
    except Exception:
        pass


def download_file(file_id: str) -> bytes:
    info = _call("getFile", {"file_id": file_id})
    url = f"https://api.telegram.org/file/bot{secret('token')}/{info['file_path']}"
    with urllib.request.urlopen(url, timeout=30) as r:
        return r.read()


def secret_ok(header: str | None) -> bool:
    expected = secret("secret")
    return bool(expected) and hmac.compare_digest(expected, header or "")


def parse(update: dict) -> dict | None:
    """One Telegram update -> {chat_id, kind: start|text|voice|button|contact, ...}."""
    if "callback_query" in update:
        cq = update["callback_query"]
        return {"chat_id": cq["message"]["chat"]["id"], "kind": "button", "data": cq.get("data", ""),
                "callback_id": cq["id"], "name": cq["from"].get("first_name", "")}
    m = update.get("message")
    if not m:
        return None
    out = {"chat_id": m["chat"]["id"], "name": m.get("from", {}).get("first_name", "")}
    text = (m.get("text") or "").strip()
    if text.startswith("/start"):
        return {**out, "kind": "start", "arg": text[6:].strip()}
    if "voice" in m:
        return {**out, "kind": "voice", "file_id": m["voice"]["file_id"]}
    if "contact" in m:
        return {**out, "kind": "contact", "phone": m["contact"].get("phone_number", "")}
    if text:
        return {**out, "kind": "text", "text": text}
    return None
