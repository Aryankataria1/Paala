import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from paala.ask import answer  # noqa: E402
from paala.risk import assess  # noqa: E402

FARMER = {"name": "हरदेव", "village": "श्रीगंगानगर"}


def night(t):
    return [{"time": "2026-01-12T05:00", "temperature_2m": t, "dew_point_2m": t - 6,
             "relative_humidity_2m": 60, "cloud_cover": 0, "wind_speed_10m": 2,
             "soil_temperature_0cm": None}]


class AskTests(unittest.TestCase):
    def setUp(self):
        self.severe = assess(night(1), "chickpea", "flowering")
        self.safe = assess(night(14), "chickpea", "flowering")

    def test_irrigation_yes_on_severe_night(self):
        a = answer("क्या आज रात सिंचाई करूं?", FARMER, self.severe)
        self.assertEqual(a["source"], "rules")
        self.assertIn("हाँ", a["text"])

    def test_irrigation_not_needed_on_safe_night(self):
        self.assertIn("ज़रूरत नहीं", answer("पानी दूं क्या?", FARMER, self.safe)["text"])

    def test_smoke_answer_gives_coldest_time(self):
        self.assertIn("सुबह 5 बजे", answer("धुआं कब करना है?", FARMER, self.severe)["text"])

    def test_off_topic_redirects_to_kvk(self):
        self.assertIn("कृषि विज्ञान केंद्र", answer("ट्रैक्टर का लोन कैसे मिलेगा?", FARMER, self.severe)["text"])

    def test_empty_question_rejected(self):
        with self.assertRaises(ValueError):
            answer("  ", FARMER, self.severe)


if __name__ == "__main__":
    unittest.main()
