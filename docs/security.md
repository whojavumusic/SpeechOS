# SpeechOS Security Guide

This document describes the security features implemented in SpeechOS,
including credential storage, voice confirmation, and safe action policies.

## Secure Credential Storage

Connectors (Google Calendar, Gmail, Slack) require API tokens to function.
SpeechOS provides secure credential storage with two backends:

### macOS Keychain (Primary)

On macOS, credentials are stored in the system Keychain using the `security`
CLI tool. Credentials are stored as generic passwords with:

- **Service**: `SpeechOS` (configurable via `SPEECHOS_KEYCHAIN_SERVICE`)
- **Account**: `<connector>.<key>` (e.g., `gmail.token`)
- **Value**: The actual credential string

The Keychain encrypts data at rest and the user is prompted for access.
This is the recommended storage method.

### Encrypted File Fallback (Non-macOS)

On other platforms, credentials are stored in `~/.speechos/credentials/`
with XOR-based encryption using a machine-specific key derived from the
system's platform UUID. The file has restricted permissions (`0o600`).

**Note**: This file-based encryption is not as strong as the macOS Keychain.
For production use, enable the Keychain backend or use environment variables.

### Usage

```python
from security.credentials import store_credential, get_credential, delete_credential

# Store a credential
store_credential("gmail", "token", "ya29.a0AfH6SMC...")

# Retrieve a credential
token = get_credential("gmail", "token")

# Delete a credential
delete_credential("gmail", "token")
```

## Voice Confirmation for Actions

SpeechOS can ask for voice confirmation before executing potentially
destructive actions. This prevents accidental commands from being executed.

### How It Works

1. An action is requested (e.g., "close Safari")
2. The action spec is checked for `requires_confirmation=True`
3. SpeechOS asks: "I need to confirm. Are you sure you want to close Safari? Say yes to continue or no to cancel."
4. If confirmed, the action executes. If denied, it's cancelled.

### Actions Requiring Confirmation

Currently, only `close_app` requires confirmation. More actions can be
added by setting `requires_confirmation=True` in `actions/catalog.py`.

### Disabling Confirmation

For development or trusted environments, voice confirmation can be disabled:

```bash
export SPEECHOS_CONFIRMATION_ENABLED=0
python main.py
```

## Safe Action Policy

SpeechOS follows a "safe by default" approach to actions:

1. **No destructive actions in v1 catalog**: Actions like `delete`, `shutdown`,
   or `kill` are intentionally excluded.
2. **`safety` field**: Each action has a `safety` field (`safe`, `confirm`, `restricted`).
3. **`planner_visible`**: Some actions (like `list_installed_apps`) are hidden
   from the planner to avoid unnecessary LLM calls.
4. **`mcp_visible`**: Some actions (like `ask_user`) are hidden from MCP clients.

### Adding New Actions

When adding new actions, follow these security guidelines:

```python
ActionSpec(
    "new_action",
    "Description",
    {"param": "string"},
    safety="safe",  # Use "confirm" for destructive actions
    requires_confirmation=False,  # Set True for actions that need voice confirmation
    planner_visible=True,
    mcp_visible=True,
)
```

## Secure Development Practices

### Token Storage

- Never store tokens in plaintext files
- Always use `security.credentials` module
- The Keychain is preferred on macOS
- Environment variables are acceptable for CI/testing

### Permission System

All connectors require explicit user approval via `config/permissions.json`.
On first use, the user is prompted: "Allow SpeechOS to use connector '<name>'?"

### Future Security Enhancements

1. **Async MCP server**: Separate MCP I/O from audio loop
2. **Token rotation**: Automated credential refresh
3. **Audit logging**: Track all destructive action executions
4. **Encrypted permissions**: Obfuscate `config/permissions.json`