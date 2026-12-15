import os
import tempfile
import unittest
from pathlib import Path

from init_db import init_sqlite


class ClubOpsIntegrationTests(unittest.TestCase):
    """End-to-end integration tests for ClubOps Flask routes, RBAC, triggers, and views."""

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test_clubops.db"
        os.environ["DB_BACKEND"] = "sqlite"
        os.environ["SQLITE_PATH"] = str(self.db_path)
        init_sqlite(self.db_path)

        from app import app
        app.config["TESTING"] = True
        self.client = app.test_client()

    def tearDown(self):
        self.tmp_dir.cleanup()

    def login_as(self, email, password="password123"):
        return self.client.post(
            "/login",
            data={"email": email, "password": password},
            follow_redirects=False,
        )

    def test_health_and_public_pages(self):
        res = self.client.get("/health")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()["database"], "sqlite")

        for route in ["/", "/login", "/register"]:
            page = self.client.get(route)
            self.assertEqual(page.status_code, 200)

    def test_auth_flow_and_registration(self):
        # Unauthenticated dashboard redirects to login
        res = self.client.get("/dashboard")
        self.assertEqual(res.status_code, 302)

        # Bad credentials
        bad = self.login_as("president@clubops.edu", "wrong-password")
        self.assertEqual(bad.status_code, 401)

        # Register new member
        reg = self.client.post(
            "/register",
            data={
                "name": "Test Student",
                "email": "student@clubops.edu",
                "password": "securepassword",
                "club_id": 1,
                "domain_id": 2,
            },
            follow_redirects=False,
        )
        self.assertEqual(reg.status_code, 302)

        # Login with new account
        ok = self.login_as("student@clubops.edu", "securepassword")
        self.assertEqual(ok.status_code, 302)
        self.assertIn("/dashboard", ok.location)

    def test_multi_club_isolation(self):
        self.login_as("president@clubops.edu")
        duties = self.client.get("/get_duties").get_json()
        # Club 1 has 6 seeded duties; Club 2 has 1 ("Calibrate Arena Kill-Switch Relays")
        self.assertEqual(len(duties), 6)
        titles = {d["duty_title"] for d in duties}
        self.assertNotIn("Calibrate Arena Kill-Switch Relays", titles)

        # Cross-club update attempt should return 404
        res = self.client.post(
            "/update_status",
            json={"assignment_id": 7, "status": "Completed"},
        )
        self.assertEqual(res.status_code, 404)

    def test_member_rbac_and_own_duty_update(self):
        self.login_as("kabir@clubops.edu")

        # Cannot create duty, event, or delete
        self.assertEqual(
            self.client.post("/api/duties", json={"duty_title": "X", "event_id": 1, "domain_id": 1, "assignee_id": 5}).status_code,
            403,
        )
        self.assertEqual(
            self.client.post("/api/events", json={"event_name": "Unauthorized Event", "event_date": "2027-02-01"}).status_code,
            403,
        )
        self.assertEqual(self.client.delete("/api/duties/4").status_code, 403)

        # Cannot update someone else's duty (assignment 1 belongs to user 3)
        self.assertEqual(
            self.client.post("/update_status", json={"assignment_id": 1, "status": "Completed"}).status_code,
            403,
        )

        # Can update own duty (assignment 4 belongs to user 5 = Kabir)
        ok = self.client.post(
            "/update_status",
            json={"assignment_id": 4, "status": "In Progress", "notes": "Checked power outlets"},
        )
        self.assertEqual(ok.status_code, 200)

    def test_domain_head_scope_and_trigger_audit_log(self):
        self.login_as("techhead@clubops.edu")

        # Domain Head of Technical (domain_id=1) cannot create in Design (domain_id=2)
        denied = self.client.post(
            "/api/duties",
            json={
                "duty_title": "Poster",
                "event_id": 1,
                "domain_id": 2,
                "assignee_id": 5,
            },
        )
        self.assertEqual(denied.status_code, 403)

        # Can create in Technical (domain_id=1)
        created = self.client.post(
            "/api/duties",
            json={
                "duty_title": "Configure GitHub Webhooks",
                "event_id": 1,
                "domain_id": 1,
                "assignee_id": 5,
                "priority": "High",
                "due_date": "2026-12-22",
            },
        )
        self.assertEqual(created.status_code, 201)
        assignment_id = created.get_json()["assignment_id"]

        # Update status and verify DB trigger logged both INSERT and UPDATE transitions
        upd = self.client.post(
            "/update_status",
            json={"assignment_id": assignment_id, "status": "Completed"},
        )
        self.assertEqual(upd.status_code, 200)

        logs = self.client.get("/api/audit_logs").get_json()
        matching = [l for l in logs if l["assignment_id"] == assignment_id]
        self.assertEqual(len(matching), 2)
        self.assertEqual(matching[0]["old_status"], "Pending")
        self.assertEqual(matching[0]["new_status"], "Completed")

    def test_president_crud_analytics_and_csv_export(self):
        self.login_as("president@clubops.edu")

        # Create event and domain
        ev_res = self.client.post(
            "/api/events",
            json={"event_name": "AI Summit 2027", "event_date": "2027-03-10", "venue": "Auditorium"},
        )
        self.assertEqual(ev_res.status_code, 201)

        dom_res = self.client.post(
            "/api/domains",
            json={"domain_name": "AI Research", "description": "Workshops & paper reading"},
        )
        self.assertEqual(dom_res.status_code, 201)

        # Analytics SQL views
        analytics = self.client.get("/api/analytics").get_json()
        self.assertTrue(len(analytics["domain_progress"]) >= 5)
        self.assertTrue(len(analytics["member_workload"]) >= 6)

        # CSV export
        csv_res = self.client.get("/api/duties/export")
        self.assertEqual(csv_res.status_code, 200)
        self.assertIn("text/csv", csv_res.content_type)
        self.assertIn("Deploy Hackathon Submission Portal", csv_res.get_data(as_text=True))

        # Delete a duty
        del_res = self.client.delete("/api/duties/4")
        self.assertEqual(del_res.status_code, 200)


if __name__ == "__main__":
    unittest.main()
