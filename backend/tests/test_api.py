import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from paala.api import route  # noqa: E402

GOOD = {"name": "गुरप्रीत", "village": "लुधियाना", "lat": 30.9, "lon": 75.85,
        "crop": "mustard", "stage": "flowering"}


class RegisterFieldTests(unittest.TestCase):
    def setUp(self):
        self.saved = []

    def post(self, body):
        return route("/fields", {}, lambda: [], body, save_field=self.saved.append)

    def test_valid_field_is_saved_with_new_id(self):
        status, field = self.post(GOOD)
        self.assertEqual(status, 201)
        self.assertTrue(field["farmer_id"].startswith("f"))
        self.assertEqual(self.saved, [field])

    def test_unknown_crop_rejected(self):
        status, _ = self.post({**GOOD, "crop": "rice"})
        self.assertEqual(status, 400)
        self.assertEqual(self.saved, [])

    def test_location_outside_india_rejected(self):
        self.assertEqual(self.post({**GOOD, "lat": 51.5, "lon": -0.1})[0], 400)

    def test_missing_name_rejected(self):
        self.assertEqual(self.post({**GOOD, "name": "  "})[0], 400)

    def test_get_still_lists_fields(self):
        status, body = route("/fields", {}, lambda: [GOOD])
        self.assertEqual((status, body), (200, [GOOD]))


if __name__ == "__main__":
    unittest.main()
