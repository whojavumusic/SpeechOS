# SpeechOS Observability Guide

This document describes the observability features in SpeechOS, including
metrics collection, latency tracking, and health checks.

## Overview

SpeechOS provides structured observability through the `observability/` module.
It tracks performance metrics across all pipeline stages and provides health
checking for external dependencies.

## Metrics Collection

### What's Tracked

The `MetricsCollector` tracks the following latency metrics:

| Metric | Description | Unit |
|--------|-------------|------|
| `capture_ms` | Time to capture audio from mic | ms |
| `stt_ms` | Speech-to-text transcription time | ms |
| `route_ms` | Intent routing decision time | ms |
| `intent_ms` | Intent parsing time | ms |
| `turn_ms` | Total turn processing time | ms |
| `round_trip_ms` | Voice command round-trip time | ms |
| `tts_ms` | Text-to-speech synthesis time | ms |

### Counters

Counters track the number of operations:

- `action.<name>.success` - Successful action executions
- `action.<name>.failure` - Failed action executions
- `action.errors` - Total action execution errors

### Gauges

Gauges track current state values (e.g., temperature, memory usage).

### Latency Statistics

For each metric, the collector provides:

| Stat | Description |
|------|-------------|
| `min` | Minimum value in window |
| `max` | Maximum value in window |
| `avg` | Average value in window |
| `p50` | Median (50th percentile) |
| `p95` | 95th percentile |
| `p99` | 99th percentile |
| `count` | Number of data points |

These stats are available for the last 60 seconds by default.

### Usage

```python
from observability.metrics import get_metrics

metrics = get_metrics()

# Record a latency measurement
metrics.record("stt_ms", 250.0)

# Increment a counter
metrics.increment("commands_executed")

# Set a gauge
metrics.gauge("memory_mb", 512.0)

# Get latency statistics
stats = metrics.get_latency_stats("stt_ms")
print(f"Avg STT latency: {stats['avg']:.1f}ms")

# Get full summary
summary = metrics.get_summary()

# Print human-readable summary
metrics.print_summary()
```

## Round-Trip Latency

Both `main.py` and `main_multiprocessing.py` track round-trip latency - the
total time from when audio capture starts to when the command is processed.

The round-trip is calculated as:
```
round_trip_ms = time.perf_counter() - t_round_trip_start
```

Where `t_round_trip_start` is captured just before `listen()` is called.

In the multi-process pipeline, round-trip latency is tracked per-message
using `correlation_id` and the message timestamp:

```python
# In brain process
round_trip_ms = (time.time() - msg.timestamp) * 1000
```

## Health Checks

The `HealthChecker` provides status checks for all SpeechOS components:

### Checks Performed

| Component | What's Checked | Method |
|-----------|---------------|--------|
| STT | Backend availability | `stt.router.available()` |
| TTS | Module loads correctly | Try-import TTS modules |
| Ollama | API connectivity | HTTP GET to `/api/tags` |
| Audio | PyAudio initialization | Try-create PyAudio instance |

### Usage

```python
from observability.metrics import get_health_checker

checker = get_health_checker()

# Check a single component
is_healthy = checker.check_component("custom", my_check_fn)

# Run all checks
results = checker.run_all_checks()
if results["healthy"]:
    print("All systems operational")
else:
    for name, healthy in results["checks"].items():
        if not healthy:
            print(f"  {name}: FAILED - {results['errors'].get(name, 'unknown')}")

# Get current status
status = checker.get_status()
```

## Multi-Process Pipeline Metrics

In the multi-process pipeline (`main_multiprocessing.py`), the `PipelineManager`
provides additional monitoring:

```python
# Get pipeline statistics
stats = manager.get_stats()
print(f"Uptime: {stats['uptime_seconds']:.0f}s")
for name, proc_stats in stats["processes"].items():
    status = "✓" if proc_stats["is_alive"] else "✗"
    print(f"  {status} {name}: {proc_stats['restart_count']} restarts")
```

## Best Practices

1. **Always record metrics** - Add `.record()` calls for any new latency-sensitive operation
2. **Use consistent metric names** - Snake case, ending in `_ms` for latencies
3. **Tag metrics with context** - Use the `tags` parameter to add dimensions
4. **Check health at startup** - Run `checker.run_all_checks()` during initialization
5. **Monitor in production** - Use `metrics.print_summary()` for periodic reporting