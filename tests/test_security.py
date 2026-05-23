"""Tests for the security module (credential storage)."""

import unittest
import os
import tempfile
import json
from unittest.mock import patch, MagicMock

from security.credentials import (
    store_credential,
    get_credential,
    delete_credential,
)


class TestCredentialStorage(unittest.TestCase):
    """Tests for credential storage operations."""

    def setUp(self):
        # Use a temporary directory for file-based storage
        self._temp_dir = tempfile.mkdtemp()
        self._orig_dir = os.environ.get("SPEECHOS_CREDENTIALS_DIR", "")
        os.environ["SPEECHOS_CREDENTIALS_DIR"] = self._temp_dir

    def tearDown(self):
        if self._orig_dir:
            os.environ["SPEECHOS_CREDENTIALS_DIR"] = self._orig_dir
        else:
            del os.environ["SPEECHOS_CREDENTIALS_DIR"]

    @patch('security.credentials._is_macos')
    def test_store_and_get_credential_file(self, mock_is_macos):
        """Test storing and retrieving credentials on non-macOS."""
        mock_is_macos.return_value = False
        
        result = store_credential("test_connector", "api_key", "secret-value-123")
        self.assertTrue(result)
        
        value = get_credential("test_connector", "api_key")
        self.assertEqual(value, "secret-value-123")

    @patch('security.credentials._is_macos')
    def test_get_nonexistent_credential(self, mock_is_macos):
        """Test getting a credential that doesn't exist."""
        mock_is_macos.return_value = False
        
        value = get_credential("nonexistent", "key")
        self.assertIsNone(value)

    @patch('security.credentials._is_macos')
    def test_delete_credential(self, mock_is_macos):
        """Test deleting a credential."""
        mock_is_macos.return_value = False
        
        store_credential("test_connector", "api_key", "secret-value-123")
        result = delete_credential("test_connector", "api_key")
        self.assertTrue(result)
        
        value = get_credential("test_connector", "api_key")
        self.assertIsNone(value)

    @patch('security.credentials._is_macos')
    def test_delete_nonexistent_credential(self, mock_is_macos):
        """Test deleting a credential that doesn't exist."""
        mock_is_macos.return_value = False
        
        result = delete_credential("nonexistent", "key")
        self.assertTrue(result)  # Should return True (nothing to delete)

    @patch('security.credentials._is_macos')
    def test_multiple_credentials_per_connector(self, mock_is_macos):
        """Test storing multiple credentials for the same connector."""
        mock_is_macos.return_value = False
        
        store_credential("connector", "token", "token-value")
        store_credential("connector", "refresh_token", "refresh-value")
        
        token = get_credential("connector", "token")
        refresh = get_credential("connector", "refresh_token")
        
        self.assertEqual(token, "token-value")
        self.assertEqual(refresh, "refresh-value")

    @patch('security.credentials._is_macos')
    def test_multiple_connectors(self, mock_is_macos):
        """Test storing credentials for multiple connectors."""
        mock_is_macos.return_value = False
        
        store_credential("gmail", "token", "gmail-token")
        store_credential("slack", "token", "slack-token")
        
        gmail = get_credential("gmail", "token")
        slack = get_credential("slack", "token")
        
        self.assertEqual(gmail, "gmail-token")
        self.assertEqual(slack, "slack-token")

    @patch('security.credentials._is_macos')
    def test_keychain_on_macos(self, mock_is_macos):
        """Test that macOS uses Keychain."""
        mock_is_macos.return_value = True
        
        with patch('subprocess.run') as mock_run:
            mock_run.return_value = MagicMock(returncode=0)
            
            result = store_credential("test", "key", "value")
            self.assertTrue(result)
            
            # Verify security CLI was called
            mock_run.assert_called()

    @patch('security.credentials._is_macos')
    def test_get_from_keychain(self, mock_is_macos):
        """Test retrieving from macOS Keychain."""
        mock_is_macos.return_value = True
        
        with patch('subprocess.run') as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout="keychain-value")
            
            value = get_credential("test", "key")
            self.assertEqual(value, "keychain-value")

    @patch('security.credentials._is_macos')
    def test_get_from_keychain_not_found(self, mock_is_macos):
        """Test retrieving non-existent credential from Keychain."""
        mock_is_macos.return_value = True
        
        with patch('subprocess.run') as mock_run:
            mock_run.return_value = MagicMock(returncode=1)
            
            value = get_credential("test", "nonexistent")
            self.assertIsNone(value)

    @patch('security.credentials._is_macos')
    def test_delete_from_keychain(self, mock_is_macos):
        """Test deleting from macOS Keychain."""
        mock_is_macos.return_value = True
        
        with patch('subprocess.run') as mock_run:
            mock_run.return_value = MagicMock(returncode=0)
            
            result = delete_credential("test", "key")
            self.assertTrue(result)


if __name__ == "__main__":
    unittest.main()