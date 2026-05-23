"""Tests for the multi-process pipeline package."""

import unittest
import time
from unittest.mock import MagicMock, patch

from pipeline.queues import (
    PipelineMessage, MessageType, PipelineQueues, create_queues,
    QueueConfig, DEFAULT_QUEUES,
)
from pipeline.watchdog import ProcessWatchdog
from pipeline.config import PipelineConfig, ProcessConfig
from pipeline.manager import PipelineManager


class TestPipelineMessage(unittest.TestCase):
    """Tests for PipelineMessage."""

    def test_serialization_roundtrip(self):
        msg = PipelineMessage(
            type=MessageType.AUDIO_PCM,
            payload={"data": b"test"},
            timestamp=1000.0,
            source="test",
            correlation_id="abc123",
        )
        data = msg.to_dict()
        restored = PipelineMessage.from_dict(data)
        self.assertEqual(restored.type, msg.type)
        self.assertEqual(restored.payload, msg.payload)
        self.assertEqual(restored.timestamp, msg.timestamp)
        self.assertEqual(restored.source, msg.source)
        self.assertEqual(restored.correlation_id, msg.correlation_id)

    def test_is_expired(self):
        msg = PipelineMessage(
            type=MessageType.HEALTH_CHECK,
            payload={},
            timestamp=time.time() - 60,  # 60 seconds ago
            source="test",
            ttl_seconds=30.0,
        )
        self.assertTrue(msg.is_expired())

    def test_not_expired_recent(self):
        msg = PipelineMessage(
            type=MessageType.HEALTH_CHECK,
            payload={},
            timestamp=time.time(),
            source="test",
            ttl_seconds=30.0,
        )
        self.assertFalse(msg.is_expired())

    def test_with_updated_timestamp(self):
        msg = PipelineMessage(
            type=MessageType.AUDIO_PCM,
            payload={},
            timestamp=1000.0,
            source="test",
        )
        updated = msg.with_updated_timestamp()
        self.assertGreater(updated.timestamp, msg.timestamp)
        self.assertEqual(updated.type, msg.type)
        self.assertEqual(updated.source, msg.source)


class TestQueueConfig(unittest.TestCase):
    """Tests for QueueConfig."""

    def test_default_configs_exist(self):
        self.assertGreater(len(DEFAULT_QUEUES), 0)

    def test_required_queues_present(self):
        names = [q.name for q in DEFAULT_QUEUES]
        required = ["audio_to_stt", "stt_to_brain", "brain_to_tts", "health"]
        for name in required:
            self.assertIn(name, names)


class TestPipelineQueues(unittest.TestCase):
    """Tests for PipelineQueues."""

    def setUp(self):
        self.queues = create_queues()

    def tearDown(self):
        self.queues.close_all()

    def test_create_queues_has_all_properties(self):
        self.assertIsNotNone(self.queues.audio_to_stt)
        self.assertIsNotNone(self.queues.stt_to_brain)
        self.assertIsNotNone(self.queues.brain_to_tts)
        self.assertIsNotNone(self.queues.tts_to_audio)
        self.assertIsNotNone(self.queues.audio_to_brain)
        self.assertIsNotNone(self.queues.brain_to_audio)
        self.assertIsNotNone(self.queues.health)

    def test_put_and_get_message(self):
        msg = PipelineMessage(
            type=MessageType.HEALTH_CHECK,
            payload={"status": "ready"},
            source="test",
        )
        self.queues.put_message("health", msg)
        retrieved = self.queues.get_message("health", timeout=1.0)
        self.assertIsNotNone(retrieved)
        self.assertEqual(retrieved.type, MessageType.HEALTH_CHECK)
        self.assertEqual(retrieved.payload["status"], "ready")

    def test_get_message_empty_queue(self):
        result = self.queues.get_message("health", timeout=0.1)
        self.assertIsNone(result)

    def test_get_expired_message_discarded(self):
        msg = PipelineMessage(
            type=MessageType.HEALTH_CHECK,
            payload={},
            timestamp=time.time() - 60,
            source="test",
            ttl_seconds=5.0,
        )
        self.queues.put_message("health", msg)
        retrieved = self.queues.get_message("health", timeout=1.0)
        self.assertIsNone(retrieved, "Expired message should be discarded")

    def test_get_nonexistent_queue(self):
        result = self.queues.get_message("nonexistent", timeout=0.1)
        self.assertIsNone(result)

    def test_put_nonexistent_queue(self):
        msg = PipelineMessage(
            type=MessageType.HEALTH_CHECK,
            payload={},
            source="test",
        )
        # Should not raise
        self.queues.put_message("nonexistent", msg)

    def test_shutdown_sends_message(self):
        self.queues.shutdown()
        msg = self.queues.get_message("health", timeout=1.0)
        self.assertIsNotNone(msg)
        self.assertEqual(msg.type, MessageType.SHUTDOWN)


class TestProcessWatchdog(unittest.TestCase):
    """Tests for ProcessWatchdog."""

    def test_watchdog_rejects_immediate_crash(self):
        """Process that crashes immediately should not restart."""
        def crash():
            pass

        with patch('multiprocessing.Process') as MockProcess:
            mock_process = MagicMock()
            mock_process.is_alive.return_value = False
            MockProcess.return_value = mock_process

            watchdog = ProcessWatchdog(
                process=mock_process,
                target=crash,
                name="test",
                restart_delay=0.01,
                max_restarts=3,
            )
            watchdog.start()
            result = watchdog.monitor()
            # Should be False because process crashed immediately (startup error)
            self.assertFalse(result)

    def test_watchdog_healthy_process(self):
        """Healthy process should return True."""
        with patch('multiprocessing.Process') as MockProcess:
            mock_process = MagicMock()
            mock_process.is_alive.return_value = True
            MockProcess.return_value = mock_process

            watchdog = ProcessWatchdog(
                process=mock_process,
                target=lambda: time.sleep(10),
                name="test",
            )
            watchdog.start()
            result = watchdog.monitor()
            self.assertTrue(result)

    def test_watchdog_get_stats(self):
        with patch('multiprocessing.Process') as MockProcess:
            mock_process = MagicMock()
            mock_process.is_alive.return_value = True
            mock_process.name = "test"
            MockProcess.return_value = mock_process

            watchdog = ProcessWatchdog(
                process=mock_process,
                target=lambda: None,
                name="test",
            )
            stats = watchdog.get_stats()
            self.assertIn("name", stats)
            self.assertIn("is_alive", stats)
            self.assertIn("restart_count", stats)
            self.assertEqual(stats["name"], "test")


class TestPipelineConfig(unittest.TestCase):
    """Tests for PipelineConfig."""

    def test_default_config_has_required_processes(self):
        config = PipelineConfig.default()
        required = ["audio", "stt", "brain", "tts"]
        for name in required:
            self.assertIn(name, config.processes)

    def test_audio_process_high_priority(self):
        config = PipelineConfig.default()
        audio = config.processes["audio"]
        self.assertEqual(audio.priority, "high")
        self.assertEqual(audio.watchdog_max_restarts, 5)

    def test_stt_process_normal_priority(self):
        config = PipelineConfig.default()
        stt = config.processes["stt"]
        self.assertEqual(stt.priority, "normal")
        self.assertEqual(stt.watchdog_max_restarts, 3)

    def test_default_config_has_required_queues(self):
        config = PipelineConfig.default()
        required = ["audio_to_stt", "stt_to_brain", "brain_to_tts", "health"]
        for name in required:
            self.assertIn(name, config.queues)

    def test_config_roundtrip(self):
        original = PipelineConfig.default()
        data = original.to_dict()
        restored = PipelineConfig.from_dict(data)
        self.assertEqual(
            original.processes["audio"].priority,
            restored.processes["audio"].priority,
        )
        self.assertEqual(
            original.queues["audio_to_stt"].max_size,
            restored.queues["audio_to_stt"].max_size,
        )

    def test_process_config_from_dict(self):
        data = {
            "priority": "high",
            "stack_size": "2MB",
            "watchdog": {
                "enabled": True,
                "max_restarts": 5,
                "restart_delay": 2.0,
            },
        }
        config = ProcessConfig.from_dict("test", data)
        self.assertEqual(config.priority, "high")
        self.assertEqual(config.watchdog_max_restarts, 5)
        self.assertEqual(config.watchdog_restart_delay, 2.0)

    def test_load_config_from_missing_file_returns_default(self):
        config = PipelineConfig.from_file("/nonexistent/path.json")
        self.assertIsInstance(config, PipelineConfig)
        self.assertIn("audio", config.processes)


class TestPipelineManager(unittest.TestCase):
    """Tests for PipelineManager."""

    def test_create_manager_with_default_config(self):
        config = PipelineConfig.default()
        manager = PipelineManager(config)
        self.assertIsNotNone(manager.config)

    def test_send_message_without_queues_raises(self):
        config = PipelineConfig.default()
        manager = PipelineManager(config)
        msg = PipelineMessage(
            type=MessageType.HEALTH_CHECK,
            payload={},
            source="test",
        )
        with self.assertRaises(RuntimeError):
            manager.send_message("health", msg)

    def test_get_stats_before_start(self):
        config = PipelineConfig.default()
        manager = PipelineManager(config)
        stats = manager.get_stats()
        self.assertFalse(stats["running"])
        self.assertIn("processes", stats)

    def test_uptime_before_start(self):
        config = PipelineConfig.default()
        manager = PipelineManager(config)
        self.assertEqual(manager.uptime, 0.0)

    def test_register_nonexistent_process(self):
        config = PipelineConfig.default()
        manager = PipelineManager(config)
        with self.assertRaises(ValueError):
            manager.register_process("nonexistent", lambda: None)


if __name__ == "__main__":
    unittest.main()