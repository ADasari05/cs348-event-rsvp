import io
import unittest
from app import create_app
from app.config import Config
from app.models import db
from app.routes import ensure_default_categories


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"


class EventRSVPTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.client = self.app.test_client()
        with self.app.app_context():
            db.create_all()
            ensure_default_categories()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def test_health_endpoint(self):
        """Health check returns online status and connected DB."""
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["status"], "online")
        self.assertTrue(data["database"]["connected"])
        print("\n  [PASS] /api/health -> status=online, db connected=True")

    def test_dynamic_categories(self):
        """Categories load from DB and accept new dynamic entries."""
        response = self.client.get("/api/categories")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data["success"])
        self.assertGreaterEqual(len(data["data"]), 5)

        add_res = self.client.post("/api/categories", json={"name": "Hackathon"})
        self.assertEqual(add_res.status_code, 201)
        self.assertEqual(add_res.get_json()["data"]["name"], "Hackathon")
        print("\n  [PASS] /api/categories -> seeded defaults + inserted 'Hackathon'")

    def test_auth_and_creator_only_event_permissions(self):
        """Only the event creator can edit or delete their event."""
        # Register User A (creator)
        reg_a = self.client.post("/api/auth/register", json={"username": "alice", "password": "password123"})
        self.assertEqual(reg_a.status_code, 201)

        # Create Event as Alice with optional image upload
        event_data = {
            "title": "CS 34800 Study Session",
            "host_name": "Alice",
            "event_date": "2026-11-20T18:00",
            "location": "WALC 1055",
            "description": "Exam prep and database review",
            "image": (io.BytesIO(b"fake-png-bytes"), "banner.png"),
        }
        create_res = self.client.post(
            "/api/events",
            data=event_data,
            content_type="multipart/form-data",
        )
        self.assertEqual(create_res.status_code, 201)
        created_event = create_res.get_json()["data"]
        event_id = created_event["id"]
        self.assertTrue(created_event["is_creator"])
        self.assertIsNotNone(created_event["image_url"])

        # Logout Alice, Register Bob
        self.client.post("/api/auth/logout")
        self.client.post("/api/auth/register", json={"username": "bob", "password": "password456"})

        # Bob can view the event via the link
        view_res = self.client.get(f"/api/events/{event_id}")
        self.assertEqual(view_res.status_code, 200)
        self.assertFalse(view_res.get_json()["data"]["is_creator"])

        # Bob CANNOT edit or delete Alice's event
        forbidden_edit = self.client.put(f"/api/events/{event_id}", json={"title": "Hacked Title"})
        self.assertEqual(forbidden_edit.status_code, 403)
        forbidden_del = self.client.delete(f"/api/events/{event_id}")
        self.assertEqual(forbidden_del.status_code, 403)

        # Login back as Alice and update event
        self.client.post("/api/auth/login", json={"username": "alice", "password": "password123"})
        ok_edit = self.client.put(f"/api/events/{event_id}", json={"title": "Updated CS 34800 Session"})
        self.assertEqual(ok_edit.status_code, 200)
        self.assertEqual(ok_edit.get_json()["data"]["title"], "Updated CS 34800 Session")
        print("\n  [PASS] Creator-only auth -> blocked non-creator PUT/DELETE (403), allowed creator update (200)")

    def test_rsvp_crud_and_filtered_report(self):
        """RSVP inserts/deletes update filtered report counts and headcounts."""
        self.client.post("/api/auth/register", json={"username": "hostuser", "password": "pw"})
        ev_res = self.client.post("/api/events", json={
            "title": "Purdue Watch Party",
            "host_name": "Host",
            "event_date": "2026-11-25T19:00",
            "location": "PMU",
            "description": "Basketball game",
        })
        event_id = ev_res.get_json()["data"]["id"]

        # Anyone with the link (even logged out) can RSVP
        self.client.post("/api/auth/logout")
        r1 = self.client.post(f"/api/events/{event_id}/rsvps", json={
            "attendee_name": "Charlie",
            "status": "Going",
            "party_size": 3,
        }).get_json()["data"]
        r2 = self.client.post(f"/api/events/{event_id}/rsvps", json={
            "attendee_name": "Dana",
            "status": "Maybe",
            "party_size": 1,
        }).get_json()["data"]

        # Query Report before change
        rep1 = self.client.get(f"/api/events/{event_id}/report?status=Going&min_guests=2").get_json()
        self.assertEqual(rep1["summary"]["total_rsvps"], 1)
        self.assertEqual(rep1["summary"]["going_headcount"], 3)

        # Add another Going RSVP with party_size=2
        self.client.post(f"/api/events/{event_id}/rsvps", json={
            "attendee_name": "Eli",
            "status": "Going",
            "party_size": 2,
        })

        # Query Report after change
        rep2 = self.client.get(f"/api/events/{event_id}/report?status=Going&min_guests=2").get_json()
        self.assertEqual(rep2["summary"]["total_rsvps"], 2)
        self.assertEqual(rep2["summary"]["going_headcount"], 5)

        # Logged-out user CANNOT delete an RSVP
        unauth_del = self.client.delete(f"/api/rsvps/{r1['id']}")
        self.assertEqual(unauth_del.status_code, 401)

        # Log in as the event owner and delete Charlie's RSVP
        self.client.post("/api/auth/login", json={"username": "hostuser", "password": "pw"})
        owner_del = self.client.delete(f"/api/rsvps/{r1['id']}")
        self.assertEqual(owner_del.status_code, 200)
        rep3 = self.client.get(f"/api/events/{event_id}/report").get_json()
        self.assertEqual(rep3["summary"]["total_rsvps"], 2)
        print("\n  [PASS] Filtered RSVP report -> before/after counts & headcounts verified; unauth delete blocked (401)")

    def test_sql_injection_protection(self):
        """SQLi payloads fail auth, escape LIKE wildcards, and store as literal text."""
        self.client.post("/api/auth/register", json={"username": "alice", "password": "secret"})
        ev = self.client.post("/api/events", json={
            "title": "Security Review",
            "host_name": "Alice",
            "event_date": "2026-12-01T18:00",
            "location": "LWSN B155",
        }).get_json()["data"]
        event_id = ev["id"]

        self.client.post(f"/api/events/{event_id}/rsvps", json={
            "attendee_name": "Normal Guest",
            "status": "Going",
            "party_size": 1,
        })

        # Auth SQLi bypass attempts must fail
        for payload in ("alice' OR '1'='1", "admin'--", "' UNION SELECT 1,2,3--"):
            res = self.client.post("/api/auth/login", json={"username": payload, "password": "x"})
            self.assertEqual(res.status_code, 401)

        # Report filter SQLi & LIKE wildcard escaping
        sqli_rep = self.client.get(
            f"/api/events/{event_id}/report?search=%27%20OR%201%3D1--"
        )
        self.assertEqual(sqli_rep.status_code, 200)
        self.assertEqual(sqli_rep.get_json()["summary"]["total_rsvps"], 0)

        wildcard_rep = self.client.get(f"/api/events/{event_id}/report?search=%25")
        self.assertEqual(wildcard_rep.status_code, 200)
        self.assertEqual(wildcard_rep.get_json()["summary"]["total_rsvps"], 0)

        bad_min = self.client.get(f"/api/events/{event_id}/report?min_guests=1%20OR%201=1")
        self.assertEqual(bad_min.status_code, 400)

        # SQLi payload in RSVP attendee_name is stored strictly as literal text
        sqli_name = "Bob'); DROP TABLE events; --"
        ins = self.client.post(f"/api/events/{event_id}/rsvps", json={
            "attendee_name": sqli_name,
            "status": "Going",
            "party_size": 1,
        })
        self.assertEqual(ins.status_code, 201)
        self.assertEqual(ins.get_json()["data"]["attendee_name"], sqli_name)
        self.assertEqual(self.client.get(f"/api/events/{event_id}").status_code, 200)
        print("\n  [PASS] SQLi protection -> auth bypass blocked (401), LIKE '%' escaped (0 matches), bad int rejected (400), DROP TABLE stored literally")

    def test_event_capacity_and_transactions(self):
        """Event max_capacity enforces limits, serves DB images, and blocks shrinking below Going count."""
        self.client.post("/api/auth/register", json={"username": "capowner", "password": "pw"})
        create_res = self.client.post(
            "/api/events",
            data={
                "title": "Limited Workshop",
                "host_name": "CapOwner",
                "event_date": "2026-12-05T15:00",
                "location": "WALC 2088",
                "max_capacity": "3",
                "image": (io.BytesIO(b"png-binary-payload"), "flyer.png"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(create_res.status_code, 201)
        ev = create_res.get_json()["data"]
        event_id = ev["id"]
        self.assertEqual(ev["max_capacity"], 3)

        # Uploaded image is served from DB endpoint
        img_res = self.client.get(ev["image_url"])
        self.assertEqual(img_res.status_code, 200)
        self.assertEqual(img_res.data, b"png-binary-payload")

        # Accept Going up to capacity (3), reject overflow (409), allow Maybe when full
        r_ok = self.client.post(f"/api/events/{event_id}/rsvps", json={
            "attendee_name": "Guest 1",
            "status": "Going",
            "party_size": 2,
        })
        self.assertEqual(r_ok.status_code, 201)

        r_over = self.client.post(f"/api/events/{event_id}/rsvps", json={
            "attendee_name": "Guest 2",
            "status": "Going",
            "party_size": 2,
        })
        self.assertEqual(r_over.status_code, 409)

        r_maybe = self.client.post(f"/api/events/{event_id}/rsvps", json={
            "attendee_name": "Guest 3",
            "status": "Maybe",
            "party_size": 2,
        })
        self.assertEqual(r_maybe.status_code, 201)

        # Cannot shrink max_capacity below confirmed Going headcount (2)
        shrink_res = self.client.put(f"/api/events/{event_id}", json={"max_capacity": 1})
        self.assertEqual(shrink_res.status_code, 409)
        print("\n  [PASS] Capacity & DB image -> DB image served (200), Going overflow blocked (409), Maybe allowed (201), shrink blocked (409)")


if __name__ == "__main__":
    unittest.main(verbosity=2)
