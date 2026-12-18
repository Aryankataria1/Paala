"""Telegram bot: linking, answers, nightly voice alerts and webhook security, with Telegram faked."""

import json
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
sys.modules.setdefault("boto3", mock.MagicMock())

import handlers  # noqa: E402
import telegram as tg  # noqa: E402
from paala.api import public  # noqa: E402

FARMER = {"farmer_id": "f1", "name": "हरदेव", "village": "श्रीगंगानगर", "lat": 29.9, "lon": 73.88,
          "crop": "chickpea", "stage": "flowering", "tg_chats": ["111"]}
RISK = {"level": "SEVERE", "coldest": {"time": "2026-01-12T07:00", "canopy_c": -1.9}}
RESULT = {"farmer_id": "f1", "farmer": FARMER, "risk": RISK, "advice": {"text": "सलाह", "source": "template"}}


class ParseTests(unittest.TestCase):
    def test_kinds(self):
        msg = lambda **m: {"message": {"chat": {"id": 5}, "from": {"first_name": "A"}, **m}}  # noqa: E731
        self.assertEqual(tg.parse(msg(text="/start f006"))["arg"], "f006")
        self.assertEqual(tg.parse(msg(text="कल रात?"))["kind"], "text")
        self.assertEqual(tg.parse(msg(voice={"file_id": "v1"}))["file_id"], "v1")
        b = tg.parse({"callback_query": {"id": "c1", "data": "q:x", "from": {}, "message": {"chat": {"id": 5}}}})
        self.assertEqual((b["kind"], b["data"], b["chat_id"]), ("button", "q:x", 5))
        self.assertIsNone(tg.parse({"edited_message": {}}))

    def test_secret_header(self):
        with mock.patch.object(tg, "secret", return_value="s"):
            self.assertTrue(tg.secret_ok("s"))
            self.assertFalse(tg.secret_ok("x"))
            self.assertFalse(tg.secret_ok(None))

    def test_public_hides_chat_ids(self):
        f = public(FARMER)
        self.assertNotIn("tg_chats", f)
        self.assertEqual(f["telegram_connected"], 1)


class BotTests(unittest.TestCase):
    def setUp(self):
        self.fields = mock.MagicMock()
        self.fields.scan.return_value = {"Items": [FARMER, {**FARMER, "farmer_id": "f2", "tg_chats": []}]}
        for p in [mock.patch.object(handlers, "FIELDS", self.fields),
                  mock.patch.object(tg, "configured", return_value=True),
                  mock.patch.object(tg, "secret_ok", return_value=True),
                  mock.patch.object(tg, "send_text"), mock.patch.object(tg, "send_voice"),
                  mock.patch.object(tg, "send_typing"), mock.patch.object(tg, "answer_callback"),
                  mock.patch.object(handlers, "polly_ogg", return_value=b"OGG"),
                  mock.patch.object(handlers, "scan_field", return_value=RESULT),
                  mock.patch.object(handlers, "outlook", return_value=[])]:
            p.start()
            self.addCleanup(p.stop)

    def post(self, update):
        return handlers.api({"rawPath": "/telegram", "requestContext": {"http": {"method": "POST"}},
                             "headers": {"X-Telegram-Bot-Api-Secret-Token": "s"}, "body": json.dumps(update)}, None)

    def test_start_links_chat_and_sends_voice(self):
        self.post({"message": {"chat": {"id": 222}, "from": {}, "text": "/start f2"}})
        updates = {c.kwargs["Key"]["farmer_id"]: c.kwargs["ExpressionAttributeValues"][":c"]
                   for c in self.fields.update_item.call_args_list}
        self.assertEqual(updates, {"f2": ["222"]})
        tg.send_voice.assert_called_once()
        self.assertEqual(tg.send_voice.call_args.args[:2], (222, b"OGG"))

    def test_button_question_is_answered_by_voice(self):
        with mock.patch.object(handlers, "answer", return_value={"text": "जवाब"}) as ans:
            self.post({"callback_query": {"id": "c", "data": "q:frost", "from": {},
                                          "message": {"chat": {"id": 111}}}})
        self.assertEqual(ans.call_args.args[0], "कल रात पाला पड़ेगा?")
        self.assertEqual(tg.send_text.call_args_list[0].args, (111, "जवाब"))
        tg.answer_callback.assert_called_once_with("c")

    def test_button_data_fits_telegram_64_byte_limit(self):
        for _, data in handlers.QUICK + handlers.DEMO_BUTTON:
            self.assertLessEqual(len(data.encode("utf-8")), 64, data)
        for _, data in handlers.QUICK:
            self.assertIn(data[2:], handlers.QUESTIONS)

    def test_unlinked_chat_gets_help_with_demo_button(self):
        self.post({"message": {"chat": {"id": 999}, "from": {}, "text": "hello"}})
        self.assertEqual(tg.send_text.call_args.kwargs["buttons"], handlers.DEMO_BUTTON)
        tg.send_voice.assert_not_called()

    def test_demo_button_links_and_sends_voice(self):
        self.post({"callback_query": {"id": "c", "data": "link:f2", "from": {}, "message": {"chat": {"id": 999}}}})
        self.assertEqual(self.fields.update_item.call_args.kwargs["Key"], {"farmer_id": "f2"})
        tg.send_voice.assert_called_once()

    def test_bad_secret_is_rejected(self):
        with mock.patch.object(tg, "secret_ok", return_value=False):
            self.assertEqual(self.post({"message": {}})["statusCode"], 403)

    def test_nightly_alert_goes_to_every_linked_chat(self):
        farmer = {**FARMER, "tg_chats": ["111", "333"]}
        self.assertEqual(handlers.telegram_alert(farmer, RESULT), "sent to 2")
        self.assertIn("भारी पाला", tg.send_text.call_args_list[0].args[1])
        self.assertEqual(handlers.telegram_alert({**FARMER, "tg_chats": []}, RESULT), "not connected")


class DailyTests(unittest.TestCase):
    def setUp(self):
        for p in [mock.patch.object(tg, "configured", return_value=True), mock.patch.object(tg, "send_text"),
                  mock.patch.object(tg, "send_voice")]:
            p.start()
            self.addCleanup(p.stop)

    def run_scan(self, level):
        fields, alerts = mock.MagicMock(), mock.MagicMock()
        fields.scan.return_value = {"Items": [FARMER]}
        risk = {**RISK, "level": level, "coldest": {"time": "2026-12-19T06:00", "canopy_c": 7.6}}
        with mock.patch.object(handlers, "FIELDS", fields), mock.patch.object(handlers, "ALERTS", alerts), \
                mock.patch.object(handlers, "scan_all", return_value=[{**RESULT, "risk": risk}]), \
                mock.patch.object(handlers, "deliver", return_value=1) as deliver:
            return handlers.nightly_scan({}, None), deliver

    def test_safe_night_sends_short_text_only(self):
        summary, deliver = self.run_scan("SAFE")
        self.assertEqual(summary["daily_sent"], 1)
        deliver.assert_not_called()
        tg.send_voice.assert_not_called()
        text = tg.send_text.call_args.args[1]
        self.assertIn("पाले का खतरा नहीं", text)
        self.assertIn("8°C", text)

    def test_watch_night_says_we_will_check_again(self):
        self.run_scan("WATCH")
        self.assertIn("हल्की संभावना", tg.send_text.call_args.args[1])

    def test_frost_night_gets_full_alert_not_daily_line(self):
        summary, deliver = self.run_scan("SEVERE")
        deliver.assert_called_once()
        self.assertEqual(summary["daily_sent"], 0)
        tg.send_text.assert_not_called()

    def test_unconnected_farmer_gets_nothing(self):
        self.assertEqual(handlers.telegram_daily({**FARMER, "tg_chats": []}, RESULT), "not connected")


if __name__ == "__main__":
    unittest.main()
