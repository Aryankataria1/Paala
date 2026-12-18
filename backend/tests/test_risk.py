from datetime import date
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from paala.advice import template_advice  # noqa: E402
from paala.risk import assess, canopy_estimate  # noqa: E402


def hour(t, cloud=0, wind=2, dew=None, soil=None, time="2026-12-18T05:00"):
    return {"time": time, "temperature_2m": t, "dew_point_2m": t - 6 if dew is None else dew,
            "relative_humidity_2m": 60, "cloud_cover": cloud, "wind_speed_10m": wind,
            "soil_temperature_0cm": soil}


class RiskTests(unittest.TestCase):
    def test_clear_calm_dry_night_cools_canopy(self):
        est, why = canopy_estimate(hour(5))
        self.assertEqual(est, 0.5)  # 5 - (1 + 2 clear + 1 calm + 0.5 dry)
        self.assertEqual(set(why), {"clear_sky", "calm_wind", "dry_air"})

    def test_cloudy_windy_night_stays_warmer(self):
        est, why = canopy_estimate(hour(5, cloud=90, wind=20, dew=4))
        self.assertEqual(est, 4.7)
        self.assertEqual(why, ["overcast"])

    def test_overcast_calm_foggy_hour_gets_no_calm_wind_cooling(self):
        # 11-12 Jan 2026 at Sri Ganganagar: 100% cloud, fog (dew point = air), calm
        est, why = canopy_estimate(hour(0.1, cloud=100, wind=4.2, dew=0.1))
        self.assertEqual(est, -0.2)
        self.assertNotIn("calm_wind", why)

    def test_flowering_mustard_severe_on_frosty_night(self):
        r = assess([hour(3), hour(8, time="2026-12-17T20:00")], "mustard", "flowering")
        self.assertEqual(r["level"], "SEVERE")
        self.assertEqual(r["coldest"]["time"], "2026-12-18T05:00")

    def test_same_night_safer_for_tillering_wheat(self):
        r = assess([hour(3)], "wheat", "tillering")
        self.assertIn(r["level"], ("SAFE", "WATCH"))

    def test_warm_night_safe(self):
        self.assertEqual(assess([hour(12, cloud=80, wind=15)], "potato", "vegetative")["level"], "SAFE")

    def test_unknown_crop_rejected(self):
        with self.assertRaises(ValueError):
            assess([hour(3)], "rice", "flowering")

    def test_hindi_advice_mentions_irrigation_when_severe(self):
        r = assess([hour(2)], "mustard", "flowering")
        text = template_advice({"name": "गुरप्रीत", "village": "लुधियाना"}, r)
        self.assertIn("सिंचाई", text)
        self.assertIn("सुबह 5 बजे", text)


if __name__ == "__main__":
    unittest.main()


class GrowthCalendarTests(unittest.TestCase):
    def test_stage_moves_with_days_after_sowing(self):
        from paala.crops import stage_on
        sown = date(2026, 10, 25)
        self.assertEqual(stage_on("chickpea", sown, date(2026, 12, 18))["stage"], "vegetative")
        self.assertEqual(stage_on("chickpea", sown, date(2026, 12, 24))["stage"], "flowering")

    def test_replay_night_from_last_season_is_aligned(self):
        from paala.crops import stage_on
        g = stage_on("mustard", date(2026, 10, 20), date(2026, 1, 11))
        self.assertEqual((g["stage"], g["days_after_sowing"]), ("flowering", 83))
