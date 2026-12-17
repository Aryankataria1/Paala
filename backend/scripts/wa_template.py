"""Create (or check) Paala's WhatsApp message template through the Meta Graph API.

    WA_TOKEN=... WA_WABA_ID=... python wa_template.py          # create, then show status
    WA_TOKEN=... WA_WABA_ID=... python wa_template.py --status # only show status

Templates are what WhatsApp lets a business send outside the 24-hour window. They
cannot carry audio, so this one says what is coming and has a "सुनें" quick-reply
button: the farmer's tap opens the window and Paala answers with the voice note.
"""

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

GRAPH = "https://graph.facebook.com/v22.0"
NAME = os.environ.get("WA_TEMPLATE", "paala_frost_alert")

TEMPLATE = {
    "name": NAME,
    "language": "hi",
    "category": "UTILITY",
    "components": [
        {"type": "HEADER", "format": "TEXT", "text": "पाला चेतावनी"},
        {
            "type": "BODY",
            "text": ("नमस्ते {{1}} जी, आज रात {{3}} में {{2}} की आशंका है। {{4}} के आसपास फसल के पास "
                     "तापमान लगभग {{5}}°C तक गिर सकता है। क्या करना है, आवाज़ में सुनने के लिए "
                     "नीचे 'सुनें' दबाएं।"),
            "example": {"body_text": [["हरदेव", "भारी पाला", "श्रीगंगानगर", "सुबह 7 बजे", "-2"]]},
        },
        {"type": "FOOTER", "text": "Paala · किसान कॉल सेंटर 1800-180-1551"},
        {"type": "BUTTONS", "buttons": [{"type": "QUICK_REPLY", "text": "सुनें"}]},
    ],
}


def call(method, url, token, payload=None):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"error": json.loads(e.read() or b"{}").get("error", {"code": e.code})}


def main():
    token, waba = os.environ.get("WA_TOKEN"), os.environ.get("WA_WABA_ID")
    if not token or not waba:
        sys.exit("Set WA_TOKEN and WA_WABA_ID")
    if "--status" not in sys.argv:
        r = call("POST", f"{GRAPH}/{waba}/message_templates", token, TEMPLATE)
        err = r.get("error", {})
        text = json.dumps(err, ensure_ascii=False).lower()
        if err and ("already" in text or err.get("error_subcode") == 2388024):
            print("Template already exists.")
        elif err:
            print(f"Template not created: {err.get('error_user_msg') or err.get('message') or err}")
        else:
            print(f"Template submitted: {r.get('status', '?')}")
    q = urllib.parse.urlencode({"name": NAME, "fields": "name,status,language,rejected_reason"})
    r = call("GET", f"{GRAPH}/{waba}/message_templates?{q}", token)
    for t in r.get("data", []):
        print(f"Template '{t['name']}' ({t['language']}): {t['status']}"
              + (f" - {t['rejected_reason']}" if t.get("rejected_reason") not in (None, "NONE") else ""))
    if "error" in r:
        print(f"Could not read template status: {r['error'].get('message')}")


if __name__ == "__main__":
    main()
