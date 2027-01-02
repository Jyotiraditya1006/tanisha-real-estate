"""End-to-end API, auth, security, and SSR tests for Tanisha Real Estate."""

import io
import os
import tempfile
import unittest

from app import create_app


class TanishaFullStackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "test.db")
        self.upload_dir = os.path.join(self.tmpdir.name, "uploads")
        os.makedirs(self.upload_dir, exist_ok=True)
        os.environ["ADMIN_EMAIL"] = "admin@test.local"
        os.environ["ADMIN_PASSWORD"] = "StrongPass!99"
        self.app = create_app(
            {
                "TESTING": True,
                "DB_PATH": self.db_path,
                "UPLOAD_FOLDER": self.upload_dir,
                "RATE_LIMIT_ENABLED": False,
            }
        )
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def login(self, email: str = "admin@test.local", password: str = "StrongPass!99"):
        res = self.client.post("/api/auth/login", json={"email": email, "password": password})
        self.assertEqual(res.status_code, 200, res.get_data(as_text=True))
        return res.get_json()["csrf_token"]

    def test_public_pages_and_security_headers(self) -> None:
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn(b"TANISHA", r.data)
        self.assertLess(len(r.data), 60_000, "Home HTML should be lightweight, not 5.9MB base64")
        self.assertEqual(r.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(r.headers.get("X-Frame-Options"), "SAMEORIGIN")
        self.assertIn("default-src 'self'", r.headers.get("Content-Security-Policy", ""))

        r_admin = self.client.get("/admin")
        self.assertEqual(r_admin.status_code, 200)

        r_404 = self.client.get("/this-does-not-exist")
        self.assertEqual(r_404.status_code, 404)

    def test_health_and_meta(self) -> None:
        h = self.client.get("/api/health").get_json()
        self.assertEqual(h["status"], "ok")
        self.assertGreaterEqual(h["counts"]["listings"], 10)

        m = self.client.get("/api/meta").get_json()
        self.assertEqual(len(m["floor_tiers"]), 4)
        self.assertGreater(len(m["sectors"]), 0)

    def test_listings_filter_and_detail_views(self) -> None:
        res = self.client.get("/api/listings?purpose=rent").get_json()
        self.assertGreater(res["total"], 0)
        for item in res["items"]:
            self.assertEqual(item["purpose"], "rent")

        res_p = self.client.get("/api/listings?floor_category=penthouse&status=all").get_json()
        self.assertGreater(res_p["total"], 0)
        slug = res_p["items"][0]["slug"]
        views_before = res_p["items"][0]["view_count"]

        page = self.client.get(f"/listings/{slug}")
        self.assertEqual(page.status_code, 200)
        detail = self.client.get(f"/api/listings/{slug}?track=0").get_json()
        self.assertEqual(detail["view_count"], views_before + 1)

    def test_lead_and_site_visit_workflows(self) -> None:
        bad = self.client.post("/api/leads", json={"name": "A", "phone": "123", "intent": "buy"})
        self.assertEqual(bad.status_code, 400)

        ok = self.client.post(
            "/api/leads",
            json={
                "name": "=FORMULA TEST",
                "phone": "+91 98200 12345",
                "email": "buyer@example.com",
                "intent": "buy",
                "property_type": "3 BHK",
                "preferred_area": "Sector 20",
                "budget": "₹1.8 Cr",
                "floor_level": 14,
            },
        )
        self.assertEqual(ok.status_code, 201)
        data = ok.get_json()
        self.assertTrue(data["ref_code"].startswith("TRE-"))
        self.assertIn("https://wa.me/", data["whatsapp_url"])

        visit = self.client.post(
            "/api/site-visits",
            json={
                "name": "Meera Nair",
                "phone": "+91 98111 22334",
                "preferred_date": "2027-01-10",
                "preferred_time": "4:00 PM – 6:00 PM",
            },
        )
        self.assertEqual(visit.status_code, 201)
        self.assertIn("lead_ref", visit.get_json())

    def test_admin_auth_csrf_and_crud(self) -> None:
        # Unauthenticated blocked
        self.assertEqual(self.client.get("/api/admin/dashboard").status_code, 401)
        self.assertEqual(self.client.post("/api/admin/listings", json={}).status_code, 401)

        csrf = self.login()

        # Missing CSRF blocked on mutations
        self.assertEqual(self.client.post("/api/admin/listings", json={"title": "Test"}).status_code, 403)

        # Create listing
        created = self.client.post(
            "/api/admin/listings",
            headers={"X-CSRF-Token": csrf},
            json={
                "title": "Test Horizon 2 BHK",
                "purpose": "buy",
                "property_type": "2 BHK",
                "sector": "Sector 18",
                "society_name": "Horizon Tower",
                "price": 13500000,
                "area_sqft": 1150,
                "floor_level": 19,
                "total_floors": 28,
                "highlights": "Near Metro\nHill View",
                "amenities": "Pool, Gym",
                "featured": True,
            },
        )
        self.assertEqual(created.status_code, 201, created.get_data(as_text=True))
        item = created.get_json()
        self.assertEqual(item["floor_category"], "sky")
        self.assertEqual(item["price_display"], "₹1.35 Cr")
        lid = item["id"]

        # Update listing
        upd = self.client.put(
            f"/api/admin/listings/{lid}",
            headers={"X-CSRF-Token": csrf},
            json={"status": "reserved", "price": 14000000},
        )
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.get_json()["status"], "reserved")

        # Image upload validation: reject fake PNG
        bad_up = self.client.post(
            "/api/admin/uploads",
            headers={"X-CSRF-Token": csrf},
            data={"file": (io.BytesIO(b"not an image"), "fake.png")},
            content_type="multipart/form-data",
        )
        self.assertEqual(bad_up.status_code, 400)

        # Valid PNG upload
        valid_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
        good_up = self.client.post(
            "/api/admin/uploads",
            headers={"X-CSRF-Token": csrf},
            data={"file": (io.BytesIO(valid_png), "photo.png")},
            content_type="multipart/form-data",
        )
        self.assertEqual(good_up.status_code, 201)
        self.assertTrue(good_up.get_json()["url"].startswith("/static/uploads/"))

        # Review moderation
        rev = self.client.post(
            "/api/reviews",
            json={
                "author_name": "Test Client",
                "role_or_sector": "Sector 6",
                "rating": 5,
                "quote": "Wonderful experience buying our first apartment in Kharghar!",
            },
        )
        rid = rev.get_json()["id"]
        pub_before = [r["id"] for r in self.client.get("/api/reviews").get_json()["items"]]
        self.assertNotIn(rid, pub_before)
        self.client.patch(f"/api/admin/reviews/{rid}", headers={"X-CSRF-Token": csrf}, json={"verified": True})
        pub_after = [r["id"] for r in self.client.get("/api/reviews").get_json()["items"]]
        self.assertIn(rid, pub_after)

        # CSV export formula-injection escape
        self.client.post(
            "/api/leads",
            json={"name": "=SUM(A1:A2)", "phone": "9820099999", "intent": "buy"},
        )
        csv_resp = self.client.get("/api/admin/leads/export.csv")
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn("'=SUM(A1:A2)", csv_resp.get_data(as_text=True))

        # Delete listing
        self.assertEqual(
            self.client.delete(f"/api/admin/listings/{lid}", headers={"X-CSRF-Token": csrf}).status_code,
            200,
        )

        # Logout invalidates session
        self.assertEqual(self.client.post("/api/auth/logout").status_code, 200)
        self.assertEqual(self.client.get("/api/admin/dashboard").status_code, 401)


if __name__ == "__main__":
    unittest.main()
