from types import SimpleNamespace

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from apps.core.zip_views import ZipInspectionThrottle


class ZipInspectionThrottleTests(SimpleTestCase):
    @override_settings(RUNCODES_ZIP_INSPECTIONS_PER_MINUTE=2)
    def test_limit_is_per_account_and_resets_next_minute(self):
        cache.clear()
        first = SimpleNamespace(user=SimpleNamespace(pk=12))
        second = SimpleNamespace(user=SimpleNamespace(pk=13))
        throttle = ZipInspectionThrottle()
        throttle.timer = lambda: 61

        self.assertTrue(throttle.allow_request(first, None))
        self.assertTrue(throttle.allow_request(first, None))
        self.assertFalse(throttle.allow_request(first, None))
        self.assertEqual(throttle.wait(), 59)
        self.assertTrue(throttle.allow_request(second, None))
        throttle.timer = lambda: 120
        self.assertTrue(throttle.allow_request(first, None))
