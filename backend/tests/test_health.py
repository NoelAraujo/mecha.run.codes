from django.test import SimpleTestCase
from django.urls import reverse


class HealthEndpointTests(SimpleTestCase):
    def test_health_returns_json_ok(self):
        response = self.client.get(reverse("health"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_readiness_reports_database_failure(self):
        from unittest.mock import patch

        from django.db import OperationalError

        with patch("apps.core.views.connection") as connection:
            connection.cursor.side_effect = OperationalError
            response = self.client.get(reverse("readiness"))

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"status": "unavailable"})

    def test_metrics_exposes_request_counters(self):
        self.client.get(reverse("health"))

        response = self.client.get(reverse("metrics"))

        self.assertContains(
            response, 'runcodes_http_requests_total{route="health",status="200"}'
        )
