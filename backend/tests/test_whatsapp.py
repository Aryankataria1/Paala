"""WhatsApp delivery and webhook, with Meta and AWS faked."""

import hashlib
import hmac
import json
import pathlib
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
sys.modules.setdefault("boto3", mock.MagicMock())

import handlers  # noqa: E402
import whatsapp as wa  # noqa: E402

FARMER = {"farmer_id": "f1", "name": "हरदेव", "village": "श्रीगंगानगर", "lat": 29.9, "lon": 73.88,
          "crop": "chickpea", "stage": "flowering", "phone": "+919876543210"}
RISK = {"level": "SEVERE", "coldest": {"time": "2026-01-12T07:00", "canopy_c": -1.9}}
RESULT = {"farmer_id": "f1", "farmer": FARMER, "risk": RISK, "advice": {"text": "सलाह", "source": "template"}}


def webhook_body(message):
    return {"entry": [{"changes": [{"value": {
        "contacts": [{"wa_id": "919876543210", "profile": {"name": "Hardev"}}],
        "messages": [{"from": "919876543210", "id": "wamid.1", **message}]}}]}]}


class ParsingTests(unittest.TestCase):
    def test_inbound_text_button_and_voice(self):
        self.assertEqual(wa.inbound(webhook_body({"type": "text", "text": {"body": "कल रात?"}}))[0]["text"], "कल रात?")
        b = wa.inbound(webhook_body({"type": "button", "button": {"payload": "listen:f1:1", "text": "सुनें"}}))[0]
        self.assertEqual(b["payload"], "listen:f1:1")
        self.assertEqual(wa.inbound(webhook_body({"type": "audio", "audio": {"id": "m1"}}))[0]["media_id"], "m1")
        self.assertEqual(wa.inbound({"entry": [{"changes": [{"value": {"statuses": [{}]}}]}]}), [])

    def test_24h_window(self):
        now = time.time()
        self.assertTrue(wa.in_window({"wa_last_in": now - 3600}, now))
        self.assertFalse(wa.in_window({"wa_last_in": now - 25 * 3600}, now))
        self.assertFalse(wa.in_window({}, now))

    def test_signature(self):
        raw = b'{"a":1}'
        good = "sha256=" + hmac.new(b"s3cret", raw, hashlib.sha256).hexdigest()
        with mock.patch.object(wa, "secret", return_value="s3cret"):
            self.assertTrue(wa.verify_signature(raw, good))
            self.assertFalse(wa.verify_signature(raw, "sha256=bad"))


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        for p in [mock.patch.object(wa, "configured", return_value=True),
                  mock.patch.object(handlers, "voice_note", side_effect=lambda text, key: key),
                  mock.patch.object(handlers, "presign", side_effect=lambda key: f"https://s3/{key}")]:
            p.start()
            self.addCleanup(p.stop)

    def test_outside_window_sends_template_with_listen_button(self):
        with mock.patch.object(wa, "send_template") as tpl, mock.patch.object(wa, "send_voice") as v:
            self.assertEqual(handlers.whatsapp_alert(FARMER, RESULT, {"ts": 5}), "template")
        to, params, payload = tpl.call_args.args
        self.assertEqual(to, "+919876543210")
        self.assertEqual(params, ["हरदेव", "भारी पाला", "श्रीगंगानगर", "सुबह 7 बजे", "-2"])
        self.assertEqual(payload, "listen:f1:5")
        v.assert_not_called()

    def test_inside_window_sends_voice_note(self):
        farmer = {**FARMER, "wa_last_in": time.time() - 60}
        with mock.patch.object(wa, "send_text") as t, mock.patch.object(wa, "send_voice") as v:
            self.assertEqual(handlers.whatsapp_alert(farmer, RESULT, {"ts": 5}), "voice")
        self.assertIn("सलाह", t.call_args.args[1])
        self.assertEqual(v.call_args.args, ("+919876543210", "https://s3/wa/f1/5.ogg"))

    def test_no_number_or_not_configured(self):
        self.assertEqual(handlers.whatsapp_alert({**FARMER, "phone": None}, RESULT, {"ts": 5}), "no number")
        with mock.patch.object(wa, "configured", return_value=False):
            self.assertEqual(handlers.whatsapp_alert(FARMER, RESULT, {"ts": 5}), "not configured")

    def test_api_error_is_reported_not_raised(self):
        with mock.patch.object(wa, "send_template", side_effect=RuntimeError("WhatsApp API 400: bad")):
            self.assertTrue(handlers.whatsapp_alert(FARMER, RESULT, {"ts": 5}).startswith("failed"))


class WebhookTests(unittest.TestCase):
    def setUp(self):
        self.fields, self.alerts = mock.MagicMock(), mock.MagicMock()
        self.fields.scan.return_value = {"Items": [FARMER]}
        for p in [mock.patch.object(handlers, "FIELDS", self.fields),
                  mock.patch.object(handlers, "ALERTS", self.alerts),
                  mock.patch.object(wa, "verify_signature", return_value=True),
                  mock.patch.object(handlers, "send_voice_alert"),
                  mock.patch.object(wa, "send_text")]:
            p.start()
            self.addCleanup(p.stop)
        self.voice_alert, self.text = handlers.send_voice_alert, wa.send_text

    def post(self, message):
        event = {"rawPath": "/whatsapp", "requestContext": {"http": {"method": "POST"}},
                 "headers": {}, "body": json.dumps(webhook_body(message))}
        return handlers.api(event, None)

    def test_handshake(self):
        with mock.patch.object(wa, "secret", return_value="tok"):
            ok = handlers.api({"rawPath": "/whatsapp", "requestContext": {"http": {"method": "GET"}},
                               "queryStringParameters": {"hub.mode": "subscribe", "hub.verify_token": "tok",
                                                         "hub.challenge": "123"}}, None)
            bad = handlers.api({"rawPath": "/whatsapp", "requestContext": {"http": {"method": "GET"}},
                                "queryStringParameters": {"hub.mode": "subscribe", "hub.verify_token": "x"}}, None)
        self.assertEqual((ok["statusCode"], ok["body"]), (200, "123"))
        self.assertEqual(bad["statusCode"], 403)

    def test_listen_button_sends_that_alerts_voice_note(self):
        self.alerts.get_item.return_value = {"Item": {"farmer_id": "f1", "ts": 5, "advice": {"text": "सलाह"}}}
        self.assertEqual(self.post({"type": "button", "button": {"payload": "listen:f1:5", "text": "सुनें"}})["statusCode"], 200)
        self.alerts.get_item.assert_called_once_with(Key={"farmer_id": "f1", "ts": 5})
        self.voice_alert.assert_called_once_with("+919876543210", "f1", "सलाह", "5")
        self.fields.update_item.assert_called_once()  # opens the 24 h window

    def test_question_is_answered_with_voice(self):
        with mock.patch.object(handlers, "scan_field", return_value=RESULT), \
                mock.patch.object(handlers, "outlook", return_value=[]), \
                mock.patch.object(handlers, "answer", return_value={"text": "जवाब"}) as ans:
            self.post({"type": "text", "text": {"body": "क्या आज रात सिंचाई करूं?"}})
        self.assertEqual(ans.call_args.args[0], "क्या आज रात सिंचाई करूं?")
        self.assertEqual(self.voice_alert.call_args.args[2], "जवाब")

    def test_unknown_number_gets_help_text(self):
        self.fields.scan.return_value = {"Items": []}
        self.post({"type": "text", "text": {"body": "hi"}})
        self.assertIn("1800-180-1551", self.text.call_args.args[1])
        self.voice_alert.assert_not_called()

    def test_retried_message_is_ignored(self):
        self.fields.scan.return_value = {"Items": [{**FARMER, "wa_last_msg": "wamid.1"}]}
        self.post({"type": "text", "text": {"body": "hi"}})
        self.voice_alert.assert_not_called()
        self.fields.update_item.assert_not_called()


class TwilioTests(unittest.TestCase):
    SECRETS = {"provider": "twilio", "twilio_sid": "AC1", "twilio_token": "tok", "twilio_from": "whatsapp:+14155238886"}

    def setUp(self):
        p = mock.patch.object(wa, "secret", side_effect=lambda k: self.SECRETS.get(k))
        p.start()
        self.addCleanup(p.stop)

    def test_provider_and_configured(self):
        self.assertEqual(wa.provider(), "twilio")
        self.assertTrue(wa.configured())

    def test_template_outside_window_is_refused(self):
        with self.assertRaises(RuntimeError):
            wa.send_template("+919876543210", ["a"], "listen:f1:1")

    def test_voice_note_is_sent_as_media(self):
        with mock.patch.object(wa, "twilio_send") as send:
            wa.send_voice("+919876543210", "https://s3/x.ogg")
        send.assert_called_once_with("+919876543210", MediaUrl="https://s3/x.ogg")

    def test_inbound_text_and_voice(self):
        m = wa.twilio_inbound({"From": "whatsapp:+919876543210", "Body": "hi", "MessageSid": "SM1", "NumMedia": "0"})[0]
        self.assertEqual((m["from"], m["text"], m["type"]), ("919876543210", "hi", "text"))
        v = wa.twilio_inbound({"From": "whatsapp:+919876543210", "Body": "", "NumMedia": "1",
                               "MediaUrl0": "https://api.twilio.com/m", "MediaContentType0": "audio/ogg"})[0]
        self.assertEqual((v["type"], v["media_id"]), ("audio", "https://api.twilio.com/m"))
        self.assertEqual(wa.twilio_inbound({"From": "whatsapp:+1", "MessageStatus": "delivered"}), [])

    def test_twiml_reply_collects_text_and_voice(self):
        wa.start_twiml_reply()
        wa.send_text("+919876543210", "पाला & सलाह")
        wa.send_voice("+919876543210", "https://s3/x.ogg?a=1&b=2")
        xml = wa.finish_twiml_reply()
        self.assertIn("<Message><Body>पाला &amp; सलाह</Body></Message>", xml)
        self.assertIn("<Message><Media>https://s3/x.ogg?a=1&amp;b=2</Media></Message>", xml)
        self.assertIsNone(wa._twiml)

    def test_signature(self):
        import base64
        url, form = "https://x.example/whatsapp/twilio", {"Body": "hi", "From": "whatsapp:+91"}
        sig = base64.b64encode(hmac.new(b"tok", (url + "Bodyhi" + "Fromwhatsapp:+91").encode(), hashlib.sha1).digest()).decode()
        self.assertTrue(wa.twilio_signature_ok(url, form, sig))
        self.assertFalse(wa.twilio_signature_ok(url, form, "bad"))

    def test_webhook_answers_registered_farmer(self):
        import urllib.parse
        form = {"From": "whatsapp:+919876543210", "Body": "hi", "MessageSid": "SM9", "NumMedia": "0"}
        event = {"rawPath": "/whatsapp/twilio", "requestContext": {"http": {"method": "POST"}, "domainName": "x.example"},
                 "headers": {}, "body": urllib.parse.urlencode(form)}
        fields = mock.MagicMock()
        fields.scan.return_value = {"Items": [FARMER]}
        with mock.patch.object(wa, "twilio_signature_ok", return_value=True) as sig, \
                mock.patch.object(handlers, "FIELDS", fields), \
                mock.patch.object(handlers, "scan_field", return_value=RESULT), \
                mock.patch.object(handlers, "send_voice_alert") as voice:
            out = handlers.api(event, None)
        self.assertEqual(out["statusCode"], 200)
        self.assertIn("<Response>", out["body"])
        self.assertEqual(sig.call_args.args[0], "https://x.example/whatsapp/twilio")
        self.assertEqual(voice.call_args.args[:3], ("+919876543210", "f1", "सलाह"))


if __name__ == "__main__":
    unittest.main()
