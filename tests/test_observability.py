"""Tests for the observability module (metrics and health checks)."""

import unittest
import time
from unittest.mock import MagicMock, patch

from observability.metrics import (
    MetricsCollector,
    HealthChecker,
    get_metrics,
    get_health_checker,
)


class TestMetricsCollector(unittest.TestCase):
    """Tests for the MetricsCollector class."""

    def setUp(self):
        self.metrics = MetricsCollector(max_points=100)

    def test_record_metric(self):
        self.metrics.record("capture_ms", 123.4)
        stats = self.metrics.get_latency_stats("capture_ms")
        self.assertEqual(stats["count"], 1)
        self.assertEqual(stats["avg"], 123.4)

    def test_multiple_records(self):
        for i in range(5):
            self.metrics.record("stt_ms", float(i * 100))
        stats = self.metrics.get_latency_stats("stt_ms")
        self.assertEqual(stats["count"], 5)
        self.assertAlmostEqual(stats["avg"], 200.0, delta=0.1)

    def test_get_latency_stats_empty(self):
        stats = self.metrics.get_latency_stats("nonexistent")
        self.assertEqual(stats["count"], 0)
        self.assertEqual(stats["min"], 0)
        self.assertEqual(stats["max"], 0)

    def test_increment_counter(self):
        self.metrics.increment("commands_executed")
        self.metrics.increment("commands_executed")
        self.metrics.increment("commands_executed")
        counters = self.metrics.get_counters()
        self.assertEqual(counters["commands_executed"], 3)

    def test_gauge(self):
        self.metrics.gauge("memory_mb", 512.0)
        gauges = self.metrics.get_gauges()
        self.assertEqual(gauges["memory_mb"], 512.0)

    def test_get_summary_structure(self):
        self.metrics.record("capture_ms", 100.0)
        self.metrics.record("stt_ms", 200.0)
        self.metrics.increment("commands", 5)
        self.metrics.gauge("temperature", 45.0)

        summary = self.metrics.get_summary()
        self.assertIn("timestamp", summary)
        self.assertIn("counters", summary)
        self.assertIn("gauges", summary)
        self.assertIn("latencies", summary)
        self.assertEqual(summary["counters"]["commands"], 5)
        self.assertEqual(summary["gauges"]["temperature"], 45.0)

    def test_percentiles(self):
        records = [10, 20, 30, 40, 50, 60, 70, 80, 90, 100]
        for v in records:
            self.metrics.record("test_latency", float(v))

        stats = self.metrics.get_latency_stats("test_latency")
        self.assertEqual(stats["count"], 10)
        self.assertEqual(stats["min"], 10)
        self.assertEqual(stats["max"], 100)
        self.assertAlmostEqual(stats["avg"], 55.0, delta=0.1)
        self.assertAlmostEqual(stats["p50"], 50.0, delta=5.0)
        self.assertAlmostEqual(stats["p95"], 95.0, delta=5.0)
        self.assertAlmostEqual(stats["p99"], 99.0, delta=5.0)

    def test_max_points_trimming(self):
        metrics = MetricsCollector(max_points=10)
        for i in range(20):
            metrics.record("test", float(i))

        stats = metrics.get_latency_stats("test")
        # Should only have kept last 10 entries
        self.assertEqual(stats["count"], 10)

    def test_window_seconds_filtering(self):
        # Record with a timestamp far in the past
        from observability.metrics import MetricPoint
        with self.metrics._lock:
            self.metrics._metrics.append(MetricPoint(
                name="old_metric",
                value=100.0,
                timestamp=time.time() - 60,  # 60 seconds ago
            ))
        stats = self.metrics.get_latency_stats("old_metric", window_seconds=1.0)
        self.assertEqual(stats["count"], 0)


class TestHealthChecker(unittest.TestCase):
    """Tests for the HealthChecker class."""

    def setUp(self):
        self.checker = HealthChecker()

    def test_check_component_success(self):
        result = self.checker.check_component("test", lambda: True)
        self.assertTrue(result)

    def test_check_component_failure(self):
        def failing_check():
            raise RuntimeError("Connection failed")

        result = self.checker.check_component("failing", failing_check)
        self.assertFalse(result)

    def test_get_status_with_no_checks(self):
        status = self.checker.get_status()
        # No checks run, so all should be empty
        self.assertFalse(status["healthy"])

    def test_get_status_after_checks(self):
        self.checker.check_component("good", lambda: True)
        self.checker.check_component("bad", lambda: False)

        status = self.checker.get_status()
        self.assertFalse(status["healthy"])
        self.assertTrue(status["checks"]["good"])
        self.assertFalse(status["checks"]["bad"])

    def test_error_tracking(self):
        def failing():
            raise RuntimeError("Timeout")

        self.checker.check_component("timed_out", failing)
        status = self.checker.get_status()
        self.assertIn("timed_out", status["errors"])
        self.assertIn("Timeout", status["errors"]["timed_out"])

    def test_run_all_checks(self):
        """Test run_all_checks returns expected structure."""
        results = self.checker.run_all_checks()

        self.assertIn("timestamp", results)
        self.assertIn("healthy", results)
        self.assertIn("checks", results)

    def test_last_check_time(self):
        self.checker.check_component("test", lambda: True)
        status = self.checker.get_status()
        self.assertIsNotNone(status["last_check"])


class TestGlobalInstances(unittest.TestCase):
    """Tests for global instance getters."""

    def test_get_metrics_returns_instance(self):
        metrics = get_metrics()
        self.assertIsInstance(metrics, MetricsCollector)

    def test_get_metrics_same_instance(self):
        m1 = get_metrics()
        m2 = get_metrics()
        self.assertIs(m1, m2)

    def test_get_health_checker_returns_instance(self):
        checker = get_health_checker()
        self.assertIsInstance(checker, HealthChecker)

    def test_get_health_checker_same_instance(self):
        c1 = get_health_checker()
        c2 = get_health_checker()
        self.assertIs(c1, c2)

    def test_print_summary_does_not_raise(self):
        metrics = MetricsCollector()
        metrics.record("capture_ms", 100.0)
        try:
            metrics.print_summary()
        except Exception as e:
            self.fail(f"print_summary raised: {e}")


if __name__ == "__main__":
    unittest.main()