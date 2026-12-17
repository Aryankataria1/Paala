import pathlib
import sys
import unittest
import urllib.error
from datetime import date
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from paala import forecast, scan  # noqa: E402

NIGHT = date(2026, 1, 11)


def hourly(t):
    times = [f"2026-01-11T{h:02d}:00" for h in range(24)] + [f"2026-01-12T{h:02d}:00" for h in range(24)]
    return {"time": times, **{k: [t] * 48 for k in forecast.BASE}}


class ForecastTests(unittest.TestCase):
    def setUp(self):
        forecast._cache.clear()

    def test_one_request_for_many_fields_and_cached(self):
        resp = [{"hourly": hourly(3)}, {"hourly": hourly(9)}]
        with mock.patch.object(forecast, "_get_json", return_value=resp) as get:
            a = forecast.get_overnight_many([(30.9, 75.85), (27.2, 77.5)], NIGHT)
            b = forecast.get_overnight_many([(27.2, 77.5)], NIGHT)  # served from cache
        self.assertEqual(get.call_count, 1)
        self.assertEqual(len(a[0]), 16)  # 18:00 .. 09:00 inclusive
        self.assertEqual(a[1][0]["temperature_2m"], 9)
        self.assertEqual(b[0][0]["temperature_2m"], 9)

    def test_retries_on_rate_limit(self):
        err = urllib.error.HTTPError("u", 429, "Too Many Requests", {}, None)
        ok = mock.MagicMock()
        ok.__enter__.return_value.read.return_value = b'{"hourly": {}}'
        with mock.patch("urllib.request.urlopen", side_effect=[err, ok]), \
             mock.patch("time.sleep") as sleep:
            self.assertEqual(forecast._get_json("http://x", {}), {"hourly": {}})
        sleep.assert_called_once()

    def test_scan_reports_weather_failure_per_field(self):
        with mock.patch.object(scan, "get_overnight_many", side_effect=RuntimeError("down")):
            out = scan.scan_all([{"farmer_id": "f1", "lat": 1, "lon": 2, "crop": "mustard",
                                  "stage": "flowering", "name": "x", "village": "y"}], NIGHT)
        self.assertIn("weather unavailable", out[0]["error"])


if __name__ == "__main__":
    unittest.main()
