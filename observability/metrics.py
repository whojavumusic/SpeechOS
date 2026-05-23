"""Structured observability for SpeechOS.

Provides metrics collection, health checks, and structured logging
for monitoring pipeline performance and system health.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
import threading


@dataclass
class MetricPoint:
    """A single metric data point."""
    name: str
    value: float
    timestamp: float = field(default_factory=time.time)
    tags: Dict[str, str] = field(default_factory=dict)
    unit: str = "ms"
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "value": self.value,
            "timestamp": self.timestamp,
            "tags": self.tags,
            "unit": self.unit,
        }


class MetricsCollector:
    """Collects and aggregates metrics from all pipeline stages."""
    
    def __init__(self, max_points: int = 1000):
        self._metrics: List[MetricPoint] = []
        self._max_points = max_points
        self._lock = threading.Lock()
        self._counters: Dict[str, int] = {}
        self._gauges: Dict[str, float] = {}
    
    def record(
        self,
        name: str,
        value: float,
        tags: Optional[Dict[str, str]] = None,
        unit: str = "ms",
    ) -> None:
        """Record a metric data point."""
        with self._lock:
            point = MetricPoint(
                name=name,
                value=value,
                tags=tags or {},
                unit=unit,
            )
            self._metrics.append(point)
            
            # Trim old metrics if over limit
            if len(self._metrics) > self._max_points:
                self._metrics = self._metrics[-self._max_points:]
    
    def increment(self, name: str, amount: int = 1) -> None:
        """Increment a counter."""
        with self._lock:
            self._counters[name] = self._counters.get(name, 0) + amount
    
    def gauge(self, name: str, value: float) -> None:
        """Set a gauge value."""
        with self._lock:
            self._gauges[name] = value
    
    def get_latency_stats(self, name: str, window_seconds: float = 60.0) -> Dict[str, float]:
        """Get latency statistics for a metric within a time window.
        
        Returns:
            Dict with min, max, avg, p50, p95, p99, count.
        """
        cutoff = time.time() - window_seconds
        
        with self._lock:
            values = [
                p.value for p in self._metrics
                if p.name == name and p.timestamp >= cutoff
            ]
        
        if not values:
            return {"min": 0, "max": 0, "avg": 0, "p50": 0, "p95": 0, "p99": 0, "count": 0}
        
        values.sort()
        return {
            "min": values[0],
            "max": values[-1],
            "avg": sum(values) / len(values),
            "p50": _percentile(values, 50),
            "p95": _percentile(values, 95),
            "p99": _percentile(values, 99),
            "count": len(values),
        }
    
    def get_counters(self) -> Dict[str, int]:
        """Get all counter values."""
        with self._lock:
            return dict(self._counters)
    
    def get_gauges(self) -> Dict[str, float]:
        """Get all gauge values."""
        with self._lock:
            return dict(self._gauges)
    
    def get_summary(self) -> Dict[str, Any]:
        """Get a summary of all metrics."""
        with self._lock:
            # Get latency stats for key metrics
            latency_metrics = [
                "capture_ms", "stt_ms", "route_ms", "intent_ms",
                "turn_ms", "round_trip_ms", "tts_ms",
            ]
            
            summary = {
                "timestamp": time.time(),
                "counters": dict(self._counters),
                "gauges": dict(self._gauges),
                "latencies": {},
            }
        
        for name in latency_metrics:
            summary["latencies"][name] = self.get_latency_stats(name)
        
        return summary
    
    def print_summary(self) -> None:
        """Print a human-readable metrics summary."""
        summary = self.get_summary()
        print("\n" + "=" * 50)
        print("SpeechOS Metrics Summary")
        print("=" * 50)
        
        print("\nCounters:")
        for name, value in summary["counters"].items():
            print(f"  {name}: {value}")
        
        print("\nGauges:")
        for name, value in summary["gauges"].items():
            print(f"  {name}: {value:.2f}")
        
        print("\nLatencies (last 60s):")
        for name, stats in summary["latencies"].items():
            if stats["count"] > 0:
                print(f"  {name}:")
                print(f"    count: {stats['count']}")
                print(f"    avg: {stats['avg']:.1f}ms")
                print(f"    p50: {stats['p50']:.1f}ms")
                print(f"    p95: {stats['p95']:.1f}ms")
                print(f"    p99: {stats['p99']:.1f}ms")
        
        print()


class HealthChecker:
    """Performs health checks on SpeechOS components."""
    
    def __init__(self):
        self._checks: Dict[str, bool] = {}
        self._last_check_time: Dict[str, float] = {}
        self._errors: Dict[str, str] = {}
    
    def check_component(self, name: str, check_fn) -> bool:
        """Run a health check for a component.
        
        Args:
            name: Component name.
            check_fn: Function that returns True if healthy, raises on failure.
        
        Returns:
            True if the component is healthy.
        """
        try:
            result = check_fn()
            self._checks[name] = result
            self._last_check_time[name] = time.time()
            if name in self._errors:
                del self._errors[name]
            return result
        except Exception as e:
            self._checks[name] = False
            self._last_check_time[name] = time.time()
            self._errors[name] = str(e)
            return False
    
    def run_all_checks(self) -> Dict[str, Any]:
        """Run all registered health checks."""
        results = {
            "timestamp": time.time(),
            "healthy": True,
            "checks": {},
            "errors": {},
        }
        
        # Check STT backend
        try:
            from stt.router import available as stt_available
            results["checks"]["stt"] = self.check_component("stt", stt_available)
        except Exception as e:
            results["checks"]["stt"] = False
            results["errors"]["stt"] = str(e)
        
        # Check TTS backend
        try:
            from tts import is_listen_blocked  # Simple check that TTS module loads
            results["checks"]["tts"] = True
        except Exception as e:
            results["checks"]["tts"] = False
            results["errors"]["tts"] = str(e)
        
        # Check Ollama connection
        try:
            import urllib.request
            ollama_host = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
            urllib.request.urlopen(f"{ollama_host}/api/tags", timeout=5)
            results["checks"]["ollama"] = True
        except Exception as e:
            results["checks"]["ollama"] = False
            results["errors"]["ollama"] = str(e)
        
        # Check audio
        try:
            import pyaudio
            p = pyaudio.PyAudio()
            p.terminate()
            results["checks"]["audio"] = True
        except Exception as e:
            results["checks"]["audio"] = False
            results["errors"]["audio"] = str(e)
        
        # Overall health
        results["healthy"] = all(results["checks"].values())
        
        return results
    
    def get_status(self) -> Dict[str, Any]:
        """Get current health status."""
        if not self._checks:
            return {
                "healthy": False,
                "checks": {},
                "errors": dict(self._errors),
                "last_check": None,
                "message": "No health checks have been run yet",
            }
        return {
            "healthy": all(self._checks.values()),
            "checks": dict(self._checks),
            "errors": dict(self._errors),
            "last_check": max(self._last_check_time.values()) if self._last_check_time else None,
        }


# Global instances
_metrics_collector: Optional[MetricsCollector] = None
_health_checker: Optional[HealthChecker] = None
_lock = threading.Lock()


def get_metrics() -> MetricsCollector:
    """Get the global metrics collector."""
    global _metrics_collector
    with _lock:
        if _metrics_collector is None:
            _metrics_collector = MetricsCollector()
        return _metrics_collector


def get_health_checker() -> HealthChecker:
    """Get the global health checker."""
    global _health_checker
    with _lock:
        if _health_checker is None:
            _health_checker = HealthChecker()
        return _health_checker


def _percentile(sorted_values: List[float], percentile: float) -> float:
    """Calculate percentile from sorted values."""
    if not sorted_values:
        return 0.0
    k = (len(sorted_values) - 1) * (percentile / 100.0)
    f = int(k)
    c = f + 1
    if c >= len(sorted_values):
        return sorted_values[f]
    return sorted_values[f] + (k - f) * (sorted_values[c] - sorted_values[f])