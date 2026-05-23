"""Security module for SpeechOS.

Provides secure credential storage and voice confirmation for actions.
"""

from security.credentials import store_credential, get_credential, delete_credential

__all__ = [
    "store_credential",
    "get_credential", 
    "delete_credential",
]