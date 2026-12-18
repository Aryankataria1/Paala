import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from paala.advice import action_lines, deg, hour_hi, of_hi, template_advice  # noqa: E402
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


class FollowUpTests(unittest.TestCase):
    def setUp(self):
        from paala.risk import assess
        hours = [{"time": f"2026-01-11T{h:02d}:00", "temperature_2m": 1.0, "dew_point_2m": -6.0,
                  "relative_humidity_2m": 60, "cloud_cover": 0, "wind_speed_10m": 2,
                  "soil_temperature_0cm": None} for h in range(18, 24)]
        self.risk = assess(hours, "chickpea", "flowering")
        self.risk["growth"] = {"auto": True, "days_after_sowing": 54, "stage": "vegetative",
                               "next_stage_hi": "फूल आना", "next_stage_in_days": 6}
        self.outlook = [{"night": f"2026-12-{d}", "level": lvl, "coldest_c": t, "stage": "vegetative"}
                        for d, lvl, t in ((18, "SAFE", 6), (19, "SEVERE", -1), (20, "WATCH", 3), (21, "SAFE", 7))]

    def test_tomorrow_uses_outlook(self):
        text = answer("कल रात पाला पड़ेगा?", FARMER, self.risk, self.outlook)["text"]
        self.assertIn("शनिवार (19) रात", text)
        self.assertIn("1 रातों", text)

    def test_stage_question_uses_sowing_date(self):
        text = answer("फसल की अवस्था क्या है?", FARMER, self.risk, self.outlook)["text"]
        self.assertIn("54 दिन", text)
        self.assertIn("6 दिन बाद", text)

    def test_tillers_word_is_not_tomorrow(self):
        # "कल्ले" (tillers) contains "कल" (tomorrow) but must not trigger the outlook
        text = answer("कल्ले कम क्यों हैं?", FARMER, self.risk, self.outlook)["text"]
        self.assertNotIn("शनिवार", text)


class ActionTests(unittest.TestCase):
    def test_small_hours_are_night_not_afternoon(self):
        self.assertEqual(hour_hi("2026-01-12T01:00"), "रात 1 बजे")
        self.assertEqual(hour_hi("2026-01-12T00:00"), "रात 12 बजे")
        self.assertEqual(hour_hi("2026-01-12T13:00"), "दोपहर 1 बजे")

    def test_smoke_window_ends_at_the_coldest_hour(self):
        r = assess(night(1), "chickpea", "flowering")  # coldest 05:00
        smoke = [line for line in action_lines(r) if "धुआं" in line][0]
        self.assertTrue(smoke.startswith("रात 2 बजे से सुबह 5 बजे तक"))
        self.assertIn("पराली न जलाएं", smoke)

    def test_field_crops_are_not_told_to_cover(self):
        r = assess(night(1), "chickpea", "flowering")
        self.assertNotIn("ढक", template_advice(FARMER, r))

    def test_tomato_nursery_is_told_to_cover(self):
        r = assess(night(1), "tomato", "nursery")
        self.assertIn("ढक", template_advice(FARMER, r))

    def test_no_minus_zero_degrees(self):
        self.assertEqual(deg(-0.2), "0°C")
        self.assertEqual(deg(-0.8), "-1°C")

    def test_hindi_oblique_before_ki(self):
        self.assertEqual(of_hi("चना"), "चने")
        self.assertEqual(of_hi("फली भरना"), "फली भरने")
        self.assertEqual(of_hi("सरसों"), "सरसों")
        r = assess(night(1), "chickpea", "flowering")
        self.assertIn("चने की फसल", template_advice(FARMER, r))

    def test_no_smoke_under_overcast_sky(self):
        hours = [{"time": "2026-01-12T07:00", "temperature_2m": 0.1, "dew_point_2m": 0.1,
                  "relative_humidity_2m": 100, "cloud_cover": 100, "wind_speed_10m": 4,
                  "soil_temperature_0cm": None}]
        r = assess(hours, "chickpea", "flowering")
        self.assertEqual(r["level"], "SEVERE")
        self.assertFalse(any("धुआं" in line for line in action_lines(r)))
        self.assertIn("फायदा नहीं", answer("धुआं कब करना है?", FARMER, r)["text"])

    def test_watch_night_is_not_alarming(self):
        r = assess(night(7), "mustard", "flowering")  # crop about 2.5 °C, limit 0 °C
        self.assertEqual(r["level"], "WATCH")
        text = template_advice(FARMER, r)
        self.assertNotIn("नुकसान झेल", text)
        self.assertIn("सीमा 0°C के करीब", text)
