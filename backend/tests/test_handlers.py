"""Lambda handler logic with AWS clients faked (no AWS account or boto3 needed)."""

import json
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
sys.modules.setdefault("boto3", mock.MagicMock())

import handlers  # noqa: E402

FARMERS = [
    {"farmer_id": "f1", "name": "हरदेव", "village": "श्रीगंगानगर", "lat": 29.9, "lon": 73.88,
     "crop": "chickpea", "stage": "flowering"},
    {"farmer_id": "f2", "name": "सुखविंदर", "village": "बठिंडा", "lat": 30.2, "lon": 74.95,
     "crop": "wheat", "stage": "tillering"},
]


def result(fid, level):
    return {"farmer_id": fid, "farmer": FARMERS[0 if fid == "f1" else 1],
            "risk": {"level": level}, "advice": {"text": f"advice {fid}", "source": "template"}}


class HandlerTests(unittest.TestCase):
    def setUp(self):
        self.fields, self.alerts = mock.MagicMock(), mock.MagicMock()
        self.fields.scan.return_value = {"Items": FARMERS}
        self.sns = mock.MagicMock()
        patches = [
            mock.patch.object(handlers, "FIELDS", self.fields),
            mock.patch.object(handlers, "ALERTS", self.alerts),
            mock.patch.object(handlers, "sns", self.sns),
            mock.patch.object(handlers, "TOPIC_ARN", "arn:topic"),
            mock.patch.object(handlers, "SITE_URL", "https://site"),
            mock.patch.object(handlers, "voice", side_effect=lambda text, key: key),
            mock.patch.object(handlers, "presign", side_effect=lambda key: f"https://s3/{key}"),
            mock.patch.object(handlers, "s3", mock.MagicMock()),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def test_nightly_scan_alerts_only_at_risk_fields(self):
        with mock.patch.object(handlers, "scan_all", return_value=[result("f1", "SEVERE"), result("f2", "SAFE")]):
            out = handlers.nightly_scan({"night": "demo"}, None)
        self.assertEqual(out, {"night": "2026-01-11", "scanned": 2, "alerts_sent": 1, "daily_sent": 0, "errors": 0})
        self.sns.publish.assert_called_once()
        subject = self.sns.publish.call_args.kwargs["Subject"]
        self.assertTrue(subject.isascii())  # SNS subjects must be ASCII
        message = self.sns.publish.call_args.kwargs["Message"]
        self.assertIn("https://site/farmer.html?id=f1&night=demo", message)
        self.assertNotIn("https://s3/", message)  # presigned links expire; the page voices fresh
        stored = [c.kwargs["Item"] for c in self.alerts.put_item.call_args_list]
        self.assertEqual([a["night"] for a in stored], ["2026-01-11", "2026-01-11"])
        self.assertTrue(stored[0]["audio_key"].startswith("alerts/f1/"))
        self.assertNotIn("audio_key", stored[1])

    def test_polly_failure_still_sends_text_alert(self):
        with mock.patch.object(handlers, "scan_all", return_value=[result("f1", "SEVERE")]), \
             mock.patch.object(handlers, "voice", side_effect=RuntimeError("polly down")):
            out = handlers.nightly_scan({}, None)
        self.assertEqual(out["alerts_sent"], 1)

    def test_dashboard_shows_the_message_that_was_sent(self):
        self.alerts.scan.return_value = {"Items": [
            {"farmer_id": "f1", "ts": 100, "night": "2026-01-11", "advice": {"text": "old"}},
            {"farmer_id": "f1", "ts": 200, "night": "2026-01-11", "advice": {"text": "sent"},
             "audio_key": "alerts/f1/200.mp3"},
            {"farmer_id": "f2", "ts": 300, "night": "2026-01-10", "advice": {"text": "other night"}},
        ]}
        body = {"night": "2026-01-11", "results": [result("f1", "SEVERE"), result("f2", "SAFE")]}
        handlers.attach_sent_alerts(body)
        self.assertEqual(body["results"][0]["advice"]["text"], "sent")
        self.assertTrue(body["results"][0]["audio_url"].startswith("https://s3/advice/v2/"))
        self.assertEqual(body["results"][1]["advice"]["text"], "advice f2")

    def test_listen_plays_polly_even_without_a_stored_voice(self):
        self.alerts.scan.return_value = {"Items": [
            {"farmer_id": "f1", "ts": 100, "night": "2026-01-11", "advice": {"text": "sent"}}]}
        handlers.s3.head_object.side_effect = RuntimeError("404")
        body = {"night": "2026-01-11", "results": [result("f1", "SEVERE"), result("f2", "SAFE")]}
        handlers.attach_sent_alerts(body)
        self.assertTrue(body["results"][0]["audio_url"].startswith("https://s3/advice/v2/"))
        self.assertNotIn("audio_url", body["results"][1])  # safe fields in the list are skipped

    def test_api_registers_field_in_dynamodb(self):
        event = {"rawPath": "/fields", "requestContext": {"http": {"method": "POST"}},
                 "body": json.dumps({"name": "राम", "village": "हिसार", "lat": 29.15, "lon": 75.72,
                                     "crop": "mustard", "stage": "flowering"})}
        resp = handlers.api(event, None)
        self.assertEqual(resp["statusCode"], 201)
        self.fields.put_item.assert_called_once()

    def test_api_rejects_bad_json(self):
        event = {"rawPath": "/ask", "requestContext": {"http": {"method": "POST"}}, "body": "{nope"}
        self.assertEqual(handlers.api(event, None)["statusCode"], 400)


if __name__ == "__main__":
    unittest.main()


class StatusTests(unittest.TestCase):
    def setUp(self):
        handlers._status_cache.update(at=0.0, value=None)
        for p in (mock.patch.object(handlers.tg, "configured", return_value=False),
                  mock.patch.object(handlers.wa, "configured", return_value=False)):
            p.start()
            self.addCleanup(p.stop)

    def _get_status(self):
        resp = handlers.api({"rawPath": "/status",
                             "requestContext": {"http": {"method": "GET"}}}, None)
        return resp["statusCode"], json.loads(resp["body"])

    def test_status_reports_transcribe_unavailable(self):
        fake = mock.MagicMock()
        fake.list_transcription_jobs.side_effect = Exception("SubscriptionRequired")
        with mock.patch.object(handlers, "transcribe", fake):
            self.assertEqual(self._get_status(), (200, {"transcribe": False, "whatsapp": False, "telegram": None}))

    def test_status_is_cached(self):
        fake = mock.MagicMock()
        with mock.patch.object(handlers, "transcribe", fake):
            self.assertEqual(self._get_status()[1], {"transcribe": True, "whatsapp": False, "telegram": None})
            self._get_status()
        self.assertEqual(fake.list_transcription_jobs.call_count, 1)


class ContactTests(unittest.TestCase):
    def setUp(self):
        self.fields, self.sns = mock.MagicMock(), mock.MagicMock()
        self.fields.scan.return_value = {"Items": [dict(FARMERS[0])]}
        for p in (mock.patch.object(handlers, "FIELDS", self.fields),
                  mock.patch.object(handlers, "sns", self.sns),
                  mock.patch.object(handlers, "TOPIC_ARN", "arn:topic")):
            p.start()
            self.addCleanup(p.stop)

    def _post(self, path, body):
        resp = handlers.api({"rawPath": path, "requestContext": {"http": {"method": "POST"}},
                             "body": json.dumps(body)}, None)
        return resp["statusCode"], json.loads(resp["body"])

    def test_contact_saves_and_subscribes_with_filter(self):
        status, out = self._post("/contact", {"farmer_id": "f1", "phone": "98765 43210",
                                              "email": "Farmer@Example.com"})
        self.assertEqual(status, 200)
        saved = self.fields.put_item.call_args.kwargs["Item"]
        self.assertEqual((saved["phone"], saved["email"]), ("+919876543210", "farmer@example.com"))
        self.assertEqual(out["phone_masked"], "+91 ••••• •3210")
        self.assertNotIn("phone", out)  # never echo full contacts publicly
        attrs = self.sns.subscribe.call_args.kwargs["Attributes"]
        self.assertEqual(json.loads(attrs["FilterPolicy"]), {"farmer_id": ["f1"]})

    def test_bad_phone_is_rejected(self):
        status, _ = self._post("/contact", {"farmer_id": "f1", "phone": "12345"})
        self.assertEqual(status, 400)
        self.fields.put_item.assert_not_called()
