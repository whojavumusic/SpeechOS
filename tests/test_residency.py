import unittest
import time
from unittest.mock import MagicMock, patch

from stt.residency import ModelResidencyManager, get_residency_manager, shutdown_residency_manager


class TestModelResidencyManager(unittest.TestCase):
    """Tests for the ModelResidencyManager class."""

    def setUp(self):
        """Reset global state before each test."""
        shutdown_residency_manager()

    def tearDown(self):
        """Clean up after each test."""
        shutdown_residency_manager()

    def test_get_or_load_loads_model(self):
        manager = ModelResidencyManager(idle_timeout_sec=60)
        mock_loader = MagicMock(return_value="mock_model")
        
        model = manager.get_or_load("test_key", mock_loader)
        
        self.assertEqual(model, "mock_model")
        mock_loader.assert_called_once()

    def test_get_or_load_caches_model(self):
        manager = ModelResidencyManager(idle_timeout_sec=60)
        mock_loader = MagicMock(return_value="mock_model")
        
        # First call loads
        manager.get_or_load("test_key", mock_loader)
        # Second call should use cache
        manager.get_or_load("test_key", mock_loader)
        
        mock_loader.assert_called_once()

    def test_get_or_load_updates_last_used(self):
        manager = ModelResidencyManager(idle_timeout_sec=60)
        mock_loader = MagicMock(return_value="mock_model")
        
        manager.get_or_load("test_key", mock_loader)
        # Small delay to ensure different timestamp
        time.sleep(0.01)
        manager.touch("test_key")
        
        # Should not raise any errors
        self.assertTrue(manager.is_loaded("test_key"))

    def test_unload_removes_model(self):
        manager = ModelResidencyManager(idle_timeout_sec=60)
        mock_loader = MagicMock(return_value="mock_model")
        
        manager.get_or_load("test_key", mock_loader)
        result = manager.unload("test_key")
        
        self.assertTrue(result)
        self.assertFalse(manager.is_loaded("test_key"))

    def test_unload_nonexistent_returns_false(self):
        manager = ModelResidencyManager(idle_timeout_sec=60)
        
        result = manager.unload("nonexistent")
        
        self.assertFalse(result)

    def test_unload_all_removes_all_models(self):
        manager = ModelResidencyManager(idle_timeout_sec=60)
        
        manager.get_or_load("key1", lambda: "model1")
        manager.get_or_load("key2", lambda: "model2")
        manager.unload_all()
        
        self.assertEqual(manager.get_loaded_models(), [])

    def test_is_loaded_returns_correct_state(self):
        manager = ModelResidencyManager(idle_timeout_sec=60)
        mock_loader = MagicMock(return_value="mock_model")
        
        self.assertFalse(manager.is_loaded("test_key"))
        manager.get_or_load("test_key", mock_loader)
        self.assertTrue(manager.is_loaded("test_key"))

    def test_get_loaded_models_returns_list(self):
        manager = ModelResidencyManager(idle_timeout_sec=60)
        
        manager.get_or_load("key1", lambda: "model1")
        manager.get_or_load("key2", lambda: "model2")
        
        loaded = manager.get_loaded_models()
        self.assertEqual(len(loaded), 2)
        self.assertIn("key1", loaded)
        self.assertIn("key2", loaded)

    def test_touch_without_loading_does_nothing(self):
        manager = ModelResidencyManager(idle_timeout_sec=60)
        
        # Touch a key that doesn't exist
        manager.touch("nonexistent")
        
        # Should not raise any errors
        self.assertFalse(manager.is_loaded("nonexistent"))

    def test_idle_timeout_unloads_models(self):
        # Use a very short timeout for testing
        manager = ModelResidencyManager(idle_timeout_sec=1)
        mock_loader = MagicMock(return_value="mock_model")
        
        manager.get_or_load("test_key", mock_loader)
        self.assertTrue(manager.is_loaded("test_key"))
        
        # Wait for timeout
        time.sleep(1.5)
        manager._cleanup_idle_models()
        
        self.assertFalse(manager.is_loaded("test_key"))

    def test_start_stop_lifecycle(self):
        manager = ModelResidencyManager(idle_timeout_sec=60)
        
        manager.start()
        self.assertTrue(manager._running)
        
        manager.stop()
        self.assertFalse(manager._running)


class TestGlobalResidencyManager(unittest.TestCase):
    """Tests for the global residency manager functions."""

    def setUp(self):
        shutdown_residency_manager()

    def tearDown(self):
        shutdown_residency_manager()

    def test_get_residency_manager_creates_instance(self):
        manager = get_residency_manager()
        self.assertIsInstance(manager, ModelResidencyManager)

    def test_get_residency_manager_returns_same_instance(self):
        manager1 = get_residency_manager()
        manager2 = get_residency_manager()
        self.assertIs(manager1, manager2)

    def test_shutdown_residency_manager(self):
        get_residency_manager()
        shutdown_residency_manager()
        
        # Should be able to get a new manager after shutdown
        new_manager = get_residency_manager()
        self.assertIsInstance(new_manager, ModelResidencyManager)


if __name__ == "__main__":
    unittest.main()