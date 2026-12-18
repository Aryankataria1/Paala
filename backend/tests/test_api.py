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


class EditDeleteFieldTests(unittest.TestCase):
    STORED = {"farmer_id": "f1", "name": "राम", "village": "हिसार", "lat": 29.15, "lon": 75.72,
              "crop": "mustard", "sowing_date": "2026-11-01", "phone": "+919876543210",
              "tg_chats": ["111"], "lang": "hi"}

    def setUp(self):
        self.saved, self.deleted = [], []

    def post(self, path, body):
        return route(path, {}, lambda: [dict(self.STORED)], body,
                     save_field=self.saved.append, delete_field=self.deleted.append)

    def test_edit_changes_details_and_keeps_contacts_and_chats(self):
        status, out = self.post("/fields/edit", {"farmer_id": "f1", "name": "रामेश्वर", "village": "हिसार",
                                                 "lat": 29.2, "lon": 75.7, "crop": "wheat",
                                                 "sowing_date": "2026-11-20"})
        self.assertEqual(status, 200)
        saved = self.saved[0]
        self.assertEqual((saved["name"], saved["crop"], saved["sowing_date"]), ("रामेश्वर", "wheat", "2026-11-20"))
        self.assertEqual((saved["phone"], saved["tg_chats"], saved["farmer_id"]), ("+919876543210", ["111"], "f1"))
        self.assertNotIn("phone", out)  # the reply is masked like every public view

    def test_edit_is_validated(self):
        status, _ = self.post("/fields/edit", {"farmer_id": "f1", "name": "x", "village": "y",
                                               "lat": 51.5, "lon": 0, "crop": "wheat", "sowing_date": "2026-11-20"})
        self.assertEqual(status, 400)
        self.assertEqual(self.saved, [])

    def test_delete_removes_the_field(self):
        self.assertEqual(self.post("/fields/delete", {"farmer_id": "f1"}), (200, {"deleted": "f1"}))
        self.assertEqual(self.deleted, ["f1"])

    def test_demo_farms_cannot_be_edited_or_removed(self):
        demo = {**self.STORED, "farmer_id": "f003"}
        for path in ("/fields/edit", "/fields/delete"):
            status, _ = route(path, {}, lambda: [demo], {**demo},
                              save_field=self.saved.append, delete_field=self.deleted.append)
            self.assertEqual(status, 403)
        self.assertEqual((self.saved, self.deleted), ([], []))
        self.assertTrue(route("/fields", {}, lambda: [demo])[1][0]["demo"])

    def test_unknown_field_is_404(self):
        self.assertEqual(self.post("/fields/delete", {"farmer_id": "nope"})[0], 404)
        self.assertEqual(self.deleted, [])

    def test_registration_without_sowing_date_says_so(self):
        status, out = route("/fields", {}, lambda: [], {**GOOD, "stage": None, "sowing_date": None},
                            save_field=lambda f: None)
        self.assertEqual((status, out["error"]), (400, "bad request: sowing date is required"))


if __name__ == "__main__":
    unittest.main()
