"""Secure credential storage for SpeechOS connectors.

Provides a Keychain-backed credential store for macOS, with a fallback
to encrypted file-based storage for other platforms.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
from typing import Optional


def _get_keychain_service() -> str:
    """Get the Keychain service name for SpeechOS."""
    return os.environ.get("SPEECHOS_KEYCHAIN_SERVICE", "SpeechOS")


def store_credential(connector: str, key: str, value: str) -> bool:
    """Store a credential securely.
    
    On macOS, uses the Keychain. On other platforms, uses encrypted file storage.
    
    Args:
        connector: Name of the connector (e.g., 'google_calendar', 'slack').
        key: Credential key (e.g., 'token', 'refresh_token').
        value: Credential value to store.
    
    Returns:
        True if storage was successful.
    """
    if _is_macos():
        return _store_in_keychain(connector, key, value)
    else:
        return _store_in_file(connector, key, value)


def get_credential(connector: str, key: str) -> Optional[str]:
    """Retrieve a credential securely.
    
    Args:
        connector: Name of the connector.
        key: Credential key.
    
    Returns:
        The credential value, or None if not found.
    """
    if _is_macos():
        return _get_from_keychain(connector, key)
    else:
        return _get_from_file(connector, key)


def delete_credential(connector: str, key: str) -> bool:
    """Delete a credential securely.
    
    Args:
        connector: Name of the connector.
        key: Credential key.
    
    Returns:
        True if deletion was successful.
    """
    if _is_macos():
        return _delete_from_keychain(connector, key)
    else:
        return _delete_from_file(connector, key)


def _is_macos() -> bool:
    """Check if running on macOS."""
    return os.name == "posix" and os.uname().sysname == "Darwin"


def _store_in_keychain(connector: str, key: str, value: str) -> bool:
    """Store credential in macOS Keychain using security CLI."""
    import subprocess
    
    service = _get_keychain_service()
    account = f"{connector}.{key}"
    
    try:
        # Delete existing entry if present
        subprocess.run(
            ["security", "delete-generic-password", "-s", service, "-a", account],
            capture_output=True,
            check=False,
        )
        
        # Store new entry
        result = subprocess.run(
            ["security", "add-generic-password", "-s", service, "-a", account, "-w", value],
            capture_output=True,
            text=True,
            check=False,
        )
        return result.returncode == 0
    except Exception as e:
        print(f"[Security] Keychain store error: {e}")
        return False


def _get_from_keychain(connector: str, key: str) -> Optional[str]:
    """Retrieve credential from macOS Keychain."""
    import subprocess
    
    service = _get_keychain_service()
    account = f"{connector}.{key}"
    
    try:
        result = subprocess.run(
            ["security", "find-generic-password", "-s", service, "-a", account, "-w"],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode == 0:
            return result.stdout.strip()
        return None
    except Exception as e:
        print(f"[Security] Keychain retrieve error: {e}")
        return None


def _delete_from_keychain(connector: str, key: str) -> bool:
    """Delete credential from macOS Keychain."""
    import subprocess
    
    service = _get_keychain_service()
    account = f"{connector}.{key}"
    
    try:
        result = subprocess.run(
            ["security", "delete-generic-password", "-s", service, "-a", account],
            capture_output=True,
            check=False,
        )
        return result.returncode == 0
    except Exception as e:
        print(f"[Security] Keychain delete error: {e}")
        return False


# File-based fallback storage (encrypted with a derived key)
_CREDENTIALS_DIR = os.path.expanduser("~/.speechos/credentials")


def _get_storage_path() -> str:
    """Get path to the credentials storage file."""
    os.makedirs(_CREDENTIALS_DIR, exist_ok=True)
    return os.path.join(_CREDENTIALS_DIR, "credentials.json")


def _derive_key() -> bytes:
    """Derive an encryption key from the machine ID."""
    # Use a combination of machine-specific values as the key
    machine_id = ""
    try:
        import subprocess
        result = subprocess.run(
            ["system_profiler", "SPHardwareDataType", "-json"],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode == 0:
            data = json.loads(result.stdout)
            machine_id = data.get("SPHardwareDataType", [{}])[0].get("platform_UUID", "")
    except:
        pass
    
    # Fallback to hostname if no platform UUID
    if not machine_id:
        machine_id = os.uname().nodename if hasattr(os, "uname") else "speechos"
    
    return hashlib.sha256(machine_id.encode()).digest()


def _encrypt(value: str) -> str:
    """Simple XOR-based encryption for credential storage."""
    key = _derive_key()
    value_bytes = value.encode("utf-8")
    encrypted = bytes(v ^ key[i % len(key)] for i, v in enumerate(value_bytes))
    return base64.b64encode(encrypted).decode("ascii")


def _decrypt(encrypted: str) -> str:
    """Decrypt a credential value."""
    key = _derive_key()
    encrypted_bytes = base64.b64decode(encrypted.encode("ascii"))
    decrypted = bytes(e ^ key[i % len(key)] for i, e in enumerate(encrypted_bytes))
    return decrypted.decode("utf-8")


def _store_in_file(connector: str, key: str, value: str) -> bool:
    """Store credential in encrypted file."""
    try:
        path = _get_storage_path()
        
        # Load existing credentials
        if os.path.exists(path):
            with open(path, "r") as f:
                credentials = json.load(f)
        else:
            credentials = {}
        
        # Store encrypted value
        if connector not in credentials:
            credentials[connector] = {}
        credentials[connector][key] = _encrypt(value)
        
        # Write back with restricted permissions
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(credentials, f, indent=2)
        
        return True
    except Exception as e:
        print(f"[Security] File store error: {e}")
        return False


def _get_from_file(connector: str, key: str) -> Optional[str]:
    """Retrieve credential from encrypted file."""
    try:
        path = _get_storage_path()
        if not os.path.exists(path):
            return None
        
        with open(path, "r") as f:
            credentials = json.load(f)
        
        if connector in credentials and key in credentials[connector]:
            return _decrypt(credentials[connector][key])
        return None
    except Exception as e:
        print(f"[Security] File retrieve error: {e}")
        return None


def _delete_from_file(connector: str, key: str) -> bool:
    """Delete credential from file."""
    try:
        path = _get_storage_path()
        if not os.path.exists(path):
            return True
        
        with open(path, "r") as f:
            credentials = json.load(f)
        
        if connector in credentials and key in credentials[connector]:
            del credentials[connector][key]
            if not credentials[connector]:
                del credentials[connector]
        
        with open(path, "w") as f:
            json.dump(credentials, f, indent=2)
        
        return True
    except Exception as e:
        print(f"[Security] File delete error: {e}")
        return False