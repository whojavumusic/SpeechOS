# SpeechOS (Jarvis)

Low-latency local voice OS for macOS. Say **Jarvis** to wake, give commands, say **Bye Jarvis** to sleep.

## Flow

1. **Sleeping** — openWakeWord listens for "Jarvis" (low CPU)
2. **Active** — full STT + fast rules or local Ollama agent for vague requests
3. **Sleep** — "Bye Jarvis" or session timeout (120s default)

Explicit commands stay on the **rule path** (no LLM): `open Safari`, `close Notes`, `search for weather`.

Vague commands use the **agent path** (Ollama + tools): *"play that song that goes boom boom pow"*, *"open that video with the girl at the beach"*.

Screen questions like *"read what's written on the screen"* use a local Ollama
vision fast path. SpeechOS captures short-lived temporary screenshots, sends
downscaled frames to the local vision model, speaks one concise answer, and
deletes the frames.

Questions and conversational turns also use the **agent path**, but return a
spoken answer instead of tool steps unless you clearly ask Jarvis to execute
something.

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-macos.txt

# Wake word models (once)
python scripts/download_wake_model.py

# Local agent planner (pick any small instruct model you have pulled)
ollama pull llama3.2:3b
ollama pull qwen2.5vl:7b   # screen vision
# or: ollama pull qwen2.5:1.5b-instruct
# or: ollama pull phi3:mini
ollama serve   # if not already running
export OLLAMA_MODEL=llama3.2:3b   # see Ollama section below

python main.py
```

### Multi-Process Pipeline (Experimental)

For improved responsiveness and fault isolation, try the experimental multi-process pipeline:

```bash
python main_multiprocessing.py
```

This runs audio capture, STT, agent planning, and TTS in separate processes with:
- **Fault isolation**: One process crash doesn't crash the entire system
- **Parallel processing**: STT and TTS can run concurrently
- **Round-trip latency tracking**: Measures total time from audio capture to TTS completion
- **Watchdog monitoring**: Automatic process restart on failure

See `docs/multi_process_pipeline_design.md` for the full architecture design.

### Using the Hugging Face Model Server (instead of Ollama)

SpeechOS can run models directly from Hugging Face, eliminating the need for a separate Ollama process:

```bash
# Install extra dependencies for the model server
pip install transformers torch pillow accelerate

# (Optional) See available model aliases
python model_server.py --list-models

# Start the model server (default: port 11434)
python model_server.py

# In another terminal, run SpeechOS as usual
python main.py
```

The model server provides an Ollama-compatible HTTP API, so existing code works unchanged. It supports:
- **Text models** for the agent/planner (e.g., `llama3.2:3b` → `meta-llama/Llama-3.2-3B-Instruct`)
- **Vision models** for screen analysis (e.g., `llava:7b` → `llava-hf/llava-1.5-7b-hf`)
- **Model caching** in `~/.cache/speechos/models/`
- **JSON format** mode for structured planner output
- **Preloading** for faster startup (`--preload-text --preload-vision`)

### Dev without wake word / Ollama

```bash
export SPEECHOS_SKIP_WAKE=1          # skip openWakeWord, start active
export SPEECHOS_WAKE_FALLBACK=stt    # or use STT-based wake
export SPEECHOS_AGENT_ENABLED=0      # rules only
python main.py
```

## Example utterances

| Say | Path |
|-----|------|
| Jarvis | Wake |
| open Safari | Rule |
| Bye Jarvis | Sleep |
| play that song that goes boom boom pow | Agent → Apple Music search |
| open that video with the girl falling at the beach | Agent → YouTube search |
| read what's written on the screen | Rule → local Ollama vision |
| read clipboard | Rule |

## Environment

| Variable | Default | Description |
|----------|---------|-------------|
| `SPEECH_BACKEND` | auto | `parakeet-mlx`, `parakeet`, `mlx`, `faster` |
| `PARAKEET_WS_URL` | — | GPU Parakeet WebSocket |
| `PARAKEET_MLX_MODEL` | `mlx-community/parakeet-tdt-0.6b-v3` | Local Parakeet MLX model |
| `TTS_BACKEND` | `kokoro` | `kokoro` or `say` |
| `TTS_ALLOW_SAY_FALLBACK` | — | Set `1` to fall back to macOS `say` if Kokoro fails |
| `OLLAMA_HOST` | `http://127.0.0.1:11434` | Ollama API |
| `OLLAMA_MODEL` | `llama3.2:3b` | Planner model (any Ollama tag you have pulled) |
| `SPEECHOS_VISION_MODEL` | `qwen2.5vl:7b` | Local Ollama vision model |
| `SPEECHOS_VISION_FALLBACK_MODEL` | `llava:7b` | Vision fallback model |
| `SPEECHOS_SCREEN_FRAMES` | `3` | Screenshots per screen-vision request |
| `SPEECHOS_SCREEN_CAPTURE_MS` | `1500` | Screen burst duration |
| `SPEECHOS_PREWARM_TTS` | `1` | Preload Kokoro after startup |
| `SPEECHOS_PREWARM_PLANNER` | `1` | Warm the Ollama planner |
| `SPEECHOS_PREWARM_VISION` | — | Set `1` to warm the vision model |
| `SPEECHOS_WAKE_FRAMEWORK` | `tflite` | openWakeWord backend (`tflite` recommended on Mac) |
| `SPEECHOS_AGENT_ENABLED` | `1` | Route vague commands to agent |
| `SPEECHOS_SKIP_WAKE` | — | Dev: auto-wake |
| `SPEECHOS_WAKE_FALLBACK` | — | `stt` = Google STT wake instead of openWakeWord |
| `SPEECHOS_WAKE_THRESHOLD` | `0.5` | openWakeWord score threshold |
| `SPEECHOS_DRY_RUN` | — | Log actions only |
| `SPEECHOS_QUIET` | — | Disable TTS |
| `WHISPER_MODEL` | `mlx-community/whisper-small-mlx` | MLX Whisper fallback model only |
| `SPEECHOS_SILENCE_MS` | `360` | End capture after this much silence |
| `SPEECHOS_MAX_UTTERANCE_MS` | `4000` | Max captured utterance duration |
| `SPEECHOS_LISTEN_TIMEOUT_MS` | `2500` | Timeout while waiting for speech |
| `SPEECHOS_TTS_COOLDOWN_MS` | `1500` | Ignore mic input after TTS (prevents echo) |
| `SPEECHOS_PLANNER_TIMEOUT_SEC` | `30` | Timeout for Ollama planner requests |
| `SPEECHOS_STT_USE_RESIDENCY` | `1` | Enable model residency management (auto-unload idle models) |
| `SPEECHOS_STT_IDLE_TIMEOUT_SEC` | `300` | Seconds of inactivity before unloading STT models |
| `SPEECHOS_TTS_STREAMING` | `1` | Enable streaming TTS playback for lower latency |
| `SPEECHOS_CONFIRMATION_ENABLED` | `1` | Enable voice confirmation for destructive actions |
| `SPEECHOS_KEYCHAIN_SERVICE` | `SpeechOS` | macOS Keychain service name for credential storage |
| `SPEECHOS_PIPELINE_CONFIG` | `config/pipeline.json` | Pipeline configuration file path |

Config file: [`config/jarvis.json`](config/jarvis.json) — wake/sleep phrases, timeout, wake models.

## Actions and MCP

Safe actions are defined in [`actions/catalog.py`](actions/catalog.py). The
agent tool list and MCP tool list are generated from that catalog so new actions
have one source of truth.

```bash
python -m mcp.server
```

The server accepts MCP-style JSON-RPC (`initialize`, `tools/list`,
`tools/call`) and the old JSON-lines shape:

```json
{"action":"open_app","target":"Safari"}
```

Destructive actions such as delete, shutdown, or kill are intentionally not in
the v1 catalog.

## Troubleshooting

### Parakeet MLX on Mac

`start.sh` defaults to `SPEECH_BACKEND=parakeet-mlx`. Install the backend with:

```bash
pip install -U parakeet-mlx
```

If you set `SPEECH_BACKEND=parakeet-mlx`, SpeechOS will not warm or fall back to
MLX Whisper unless you also set `SPEECHOS_STT_FALLBACK=1`.

### Whisper downloads on startup (not during your command)

MLX Whisper is now only used as a fallback backend. If you intentionally use it,
the first run downloads weights during `Preloading STT`. Use a smaller model for
faster preload:

```bash
export WHISPER_MODEL=mlx-community/whisper-tiny
python main.py
```

### `Unable to find application named 'Safari for me.'`

Fixed: filler words (`for me`, `please`) are stripped before opening apps. You can say *"open Safari for me"* naturally.

### `Unable to find application named 'YouTube'`

YouTube is opened in the **browser** via [`config/web_apps.json`](config/web_apps.json), not as a Mac app. Add more sites there as needed.

### Agent responds after errors like "Failed to open..."

That was **TTS echo** from your speakers being transcribed again. A 1.5s cooldown after each `say` now ignores the mic; status phrases like *"failed to open"* are also filtered.

### STT wake mis-hears "Jarvis"

`SPEECHOS_WAKE_FALLBACK=stt` uses Google cloud STT and may hear *"is Jarvis"*. Prefer openWakeWord after `python scripts/download_wake_model.py`, and say **"hey Jarvis"**.

### Ollama model choice

Set any model you have installed:

```bash
export OLLAMA_MODEL=llama3.2:3b
export SPEECHOS_VISION_MODEL=qwen2.5vl:7b
# export OLLAMA_MODEL=qwen2.5:1.5b-instruct
# export OLLAMA_MODEL=phi3:mini
# export OLLAMA_MODEL=deepseek-r1:1.5b
```

**Light models that work well:** `qwen2.5:1.5b-instruct`, `phi3:mini`, `llama3.2:1b`, `llama3.2:3b`.

For screen vision, use an Ollama vision model such as `qwen2.5vl:7b` or
`llava:7b`.

**DeepSeek R1** (`deepseek-r1:1.5b`) can work but often wraps answers in `...` reasoning blocks, which breaks strict JSON planning. Prefer an **instruct** (non-R1) model for the agent, or use heuristic-only mode if Ollama returns bad JSON:

```bash
export OLLAMA_MODEL=deepseek-r1:1.5b
# agent/heuristic.py still runs searches when the planner fails
```

### Wake word setup

openWakeWord model key is **`hey_jarvis`** (detects “hey jarvis”; plain “jarvis” may work but is less reliable):

```bash
python scripts/download_wake_model.py
# downloads hey_jarvis_v0.1.tflite into site-packages/openwakeword/resources/models/
```

If download fails offline, use STT wake: `export SPEECHOS_WAKE_FALLBACK=stt`

## GPU Parakeet STT (optional)

```bash
# GPU host
cd services/parakeet_server && pip install -r requirements-gpu.txt
PARAKEET_DEV_MODE=1 python server.py

# Mac
export PARAKEET_WS_URL=ws://<gpu-ip>:8765
python main.py
```

## Tests

## MCP Connectors (Google Calendar, Gmail, Slack)

This repository includes MCP connector implementations under `connectors/mcp/`.

Setup summary:

- Google Calendar & Gmail
	- Place your OAuth client secrets JSON (from Google Cloud Console) at either:
		- `connectors/mcp/google_calendar/client_secret.json` (or the gmail connector folder), or
		- point the `GOOGLE_CLIENT_SECRETS` env var to the file path.
	- The first time a connector is used it will open a local browser window to complete the installed-app OAuth flow and store a token at `config/connectors/google/token.json`.
	- Scopes used:
		- Google Calendar: `https://www.googleapis.com/auth/calendar`
		- Gmail: `https://www.googleapis.com/auth/gmail.readonly` and `https://www.googleapis.com/auth/gmail.send`

- Slack
	- Provide a bot token either via `SLACK_BOT_TOKEN` env var or place it at `config/connectors/slack/token.txt`.

Permissions

On first use of a connector the MCP host will prompt on the CLI: "Allow SpeechOS to use connector '<name>'? [yes/no]" and store the response in `config/permissions.json`.

Notes

- The connectors included are full implementations and will attempt to use the real remote APIs. They will raise informative errors when credentials are not configured.
- When running CI, either mock connector usage or pre-seed `config/permissions.json` and connector tokens to avoid interactive prompts.

```bash
python -m unittest discover -s tests -v
```

## Project layout

```
audio/       capture, listen, wake, session
agent/       Ollama planner, tool loop, heuristics
actions/     central safe action catalog + registry
vision/      local Ollama screen vision
intent/      rules + router
executors/   macOS tools (search, open URL, apps)
mcp/         MCP-compatible action server
pipeline/    multi-process pipeline (experimental)
security/    secure credential storage (Keychain/encrypted)
observability/ metrics collection and health checks
config/      jarvis.json, app aliases, pipeline config
services/    GPU Parakeet server
```
