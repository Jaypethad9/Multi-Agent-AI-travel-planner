"""Exercise the real graph and Django views with offline provider responses."""
import json
import socket
from collections import deque
from unittest.mock import patch

from django.test import Client, TestCase, override_settings


@override_settings(PLANNER_BROWSER_LIMIT=6, PLANNER_SERVICE_LIMIT=20)
class PlannerTests(TestCase):
    def setUp(self):
        self.enterContext(patch("planner.rate_limit._requests", deque()))
        self.enterContext(patch.dict("os.environ", {"GROQ_API_KEY": "offline-test"}))
        self.enterContext(patch("config.SQLITE_PATH", ":memory:"))
        # Windows asyncio uses loopback sockets to wake its event loop.
        connect = socket.socket.connect

        def local_only(sock, address):
            if isinstance(address, tuple) and address[0] in ("127.0.0.1", "::1"):
                return connect(sock, address)
            raise AssertionError("External network disabled")

        self.enterContext(patch("socket.socket.connect", local_only))
        self.client.get("/")

    def test_dashboard_and_health(self):
        self.assertContains(self.client.get("/"), 'id="trip"')
        self.assertEqual(self.client.get("/health/").content, b"ok")

    def test_csrf_required(self):
        response = Client(enforce_csrf_checks=True).post("/api/plan/", {})
        self.assertEqual(response.status_code, 403)

    def test_empty_plan(self):
        response = self.client.post("/api/plan/", {"query": " "}, content_type="application/json")
        self.assertEqual(response.status_code, 400)

    @override_settings(PLANNER_BROWSER_LIMIT=1, PLANNER_SERVICE_LIMIT=2)
    def test_quota_and_expiry(self):
        from planner.rate_limit import check_quota

        with patch("planner.rate_limit.monotonic", return_value=100) as clock:
            self.assertIsNone(check_quota("a"))
            blocked = check_quota("a")
            self.assertEqual(blocked.status_code, 429)
            self.assertEqual(blocked["Retry-After"], "3600")
            self.assertIsNone(check_quota("b"))
            self.assertEqual(check_quota("c").status_code, 429)
            clock.return_value += 3600
            self.assertIsNone(check_quota("a"))

    def test_weather_location(self):
        from agents import weather_location

        self.assertEqual(weather_location({"destination": "Japan"}), "Tokyo,JP")
        self.assertEqual(weather_location({"destination": "Mumbai (BOM), India"}), "Mumbai")
        self.assertEqual(weather_location({"destination": "Japan", "weather_city": "Kyoto,JP"}), "Kyoto,JP")

    def test_stream_revision_and_approval_with_missing_weather(self):
        replies = [
            '{"allowed":true}',
            '{"selected_agents":["weather_agent","itinerary_agent"],"trip_constraints":{"destination":"Japan"}}',
            "Day 1: Tokyo",
            "Day 1: Kyoto",
            "Final itinerary for Kyoto",
        ]
        self.enterContext(patch("agents._llm_text", side_effect=replies))
        weather = self.enterContext(patch("agents.weather_snapshot", return_value=(None, None)))
        response = self.client.post(
            "/api/plan/", {"query": "Plan a trip to Japan"},
            content_type="application/json", HTTP_ACCEPT="application/x-ndjson",
        )
        events = [json.loads(line) for line in b"".join(response.streaming_content).splitlines()]
        weather.assert_awaited_once_with("Tokyo,JP")
        self.assertTrue(events[-1]["waiting_for_approval"])
        self.assertEqual(events[-1]["result"]["itinerary"], "Day 1: Tokyo")
        thread = events[-1]["thread_id"]
        url = f"/api/trips/{thread}/"
        self.assertEqual(Client().get(url).status_code, 404)
        self.assertTrue(self.client.get(url).json()["resumable"])

        def review(approved, feedback=""):
            return self.client.post(
                "/api/approve/", {"thread_id": thread, "approved": approved, "feedback": feedback},
                content_type="application/json",
            ).json()

        self.assertEqual(review(False, "Visit Kyoto")["result"]["itinerary"], "Day 1: Kyoto")
        self.assertFalse(review(True)["waiting_for_approval"])
        saved = self.client.get(url).json()
        self.assertFalse(saved["resumable"])
        self.assertEqual(saved["result"]["final_response"], replies[-1])
