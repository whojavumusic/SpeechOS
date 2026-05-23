---
name: App discovery resolver
overview: SpeechOS fails on unknown apps because it only uses a static alias map and truncates multi-word names to the first token before calling `open -a`. Add installed-app discovery with fuzzy matching and launch by `.app` path when the display name does not match.
todos:
  - id: fix-normalize
    content: Change normalize_open_target to return full phrase when no alias; add test for Ableton Live
    status: pending
  - id: app-discovery
    content: "Add executors/app_discovery.py: scan .app bundles, plist names, fuzzy resolve with cached index"
    status: pending
  - id: wire-executor
    content: Update MacExecutor._open_app to resolve app then open -a with path fallback
    status: pending
  - id: shared-aliases
    content: Deduplicate alias loading into one config helper used by normalize, rules, discovery
    status: pending
  - id: tests-docs
    content: Add test_app_discovery.py fixture tests and README note for unknown apps
    status: pending
  - id: todo-1779483846853-blawhlf4r
    content: see how can text-to-speech model can be replaced with Kokoro-82M install everything needed and replace.
    status: pending
isProject: false
---

# Fix unknown app launching (e.g. Ableton Live)

## What went wrong (your trace)

```mermaid
flowchart LR
  STT["STT: Open Ableton Live"] --> Parse["parse_intent: open_app"]
  Parse --> Norm["normalize_open_target"]
  Norm --> Trunc["target = Ableton"]
  Trunc --> Open["open -a Ableton"]
  Open --> Fail["macOS: app not found"]
```

Two separate bugs, not STT or routing:

| Step | What happened | Why it failed |
|------|----------------|---------------|
| [`intent/normalize.py`](intent/normalize.py) L47-52 | `"Ableton Live"` → `"Ableton"` | When no alias exists, code returns **only the first word** |
| [`executors/mac.py`](executors/mac.py) L90-94 | `open -a Ableton` | No static alias; macOS has no app named `Ableton` |
| On disk (your Mac) | `Ableton Live 12 Suite.app` | Bundle `CFBundleName` is `"Live"` — even `"Ableton Live"` may not match `open -a` without discovery |

Intent parsing and routing worked correctly (`rule`, `open_app`, confidence 1.0). The gap is **app name resolution**, not the speech/LLM model.

## Recommended architecture

```mermaid
flowchart TD
  spoken["spoken target e.g. Ableton Live"]
  aliases["config/app_aliases.json"]
  discover["discover installed .app bundles"]
  score["fuzzy score + pick best"]
  launch["launch: open -a name OR open /path/to.app"]

  spoken --> aliases
  aliases -->|hit| launch
  aliases -->|miss| discover
  discover --> score
  score --> launch
```

Keep [`config/app_aliases.json`](config/app_aliases.json) for common shortcuts (`chrome` → `Google Chrome`). Add dynamic discovery for everything else.

## Implementation plan

### 1. Stop truncating multi-word app names

**File:** [`intent/normalize.py`](intent/normalize.py)

Change the fallback at L52 from `return first` to `return t` (full cleaned phrase after filler/punctuation strip).

- `"Ableton Live"` stays `"Ableton Live"`
- `"Safari for me"` still → `"Safari"` (single word unchanged)
- Alias lookups on full string and first token remain as-is

**Tests:** extend [`tests/test_normalize.py`](tests/test_normalize.py) with `normalize_open_target("Ableton Live") == "Ableton Live"`.

### 2. New app discovery module

**New file:** `executors/app_discovery.py` (or `utils/app_discovery.py`)

Responsibilities:

- **Scan** (once, cached in memory): `/Applications`, `~/Applications`, `/System/Applications`
- **Index** each `*.app`:
  - `path` (e.g. `/Applications/Ableton Live 12 Suite.app`)
  - `bundle_name` = folder name without `.app` (primary launch string for `open -a`)
  - Optional: `CFBundleName` / `CFBundleDisplayName` from `Info.plist` via `plistlib` (handles odd cases like Ableton’s internal name `"Live"`)
- **Resolve(query)**:
  1. Lowercase normalize query
  2. Exact match on alias map (reuse existing JSON loader or shared helper)
  3. Case-insensitive exact match on `bundle_name` or plist names
  4. **Substring / token match**: all query tokens appear in candidate name (e.g. `ableton` + `live` ⊆ `Ableton Live 12 Suite`)
  5. Return best-scoring candidate; if top two scores are within a small margin, return `None` + candidates list for optional disambiguation

Scoring sketch (simple, no new dependencies):

```python
# exact > all tokens in name > query substring of name
# penalize extra length slightly so "Ableton Live" beats unrelated long names
```

**Launch preference:** return both `display_name` (for TTS) and `path`. Prefer `open <path>` when discovery found a unique match — more reliable than `open -a` for versioned names (`Ableton Live 12 Suite`).

Optional **mdfind** fallback only if filesystem scan finds nothing (slow path); primary scan is enough for typical `/Applications` installs.

### 3. Wire discovery into the executor

**File:** [`executors/mac.py`](executors/mac.py) — `_open_app`

Replace direct `open -a target` with:

```python
resolved = resolve_app(target)  # new helper
if not resolved:
    speak("I couldn't find an app matching ...")
    return False
speak(f"Opening {resolved.spoken_name}")
# try open -a resolved.bundle_name; on failure open resolved.path
```

Flow:

1. `web_apps.json` check (unchanged)
2. `resolve_app(target)` → path + name
3. Try `open -a <bundle_name>`; on non-zero exit, `open <path>`
4. Log resolved path in debug for troubleshooting

This automatically fixes **agent** `open_app` tool calls too ([`agent/tools.py`](agent/tools.py) already delegates to `MacExecutor`).

### 4. Deduplicate alias loading

Today aliases load separately in [`intent/rules.py`](intent/rules.py) and [`intent/normalize.py`](intent/normalize.py). Move `_load_aliases()` to a small shared module (e.g. `config/aliases.py`) so discovery and normalization use one source.

### 5. Optional polish (same PR or follow-up)

| Enhancement | Effort | Value |
|-------------|--------|-------|
| Add `"ableton": "Ableton Live 12 Suite"` to `app_aliases.json` | Trivial | Fast path for your install only; version-specific |
| Preload app index at startup next to [`stt/preload.py`](stt/preload.py) | Low | Avoids ~50–200ms scan on first `open` |
| `~/.config/speechos/user_aliases.json` merged with defaults | Medium | Learn nicknames after successful opens |
| Rule-path `ask_user` when 2+ close matches | Medium | "Did you mean X or Y?" |

### 6. Tests and docs

- **Unit tests** (`tests/test_app_discovery.py`): mock a fake app list fixture; assert `ableton` / `ableton live` → `Ableton Live 12 Suite`
- **Integration test** (optional, macOS-only): skip if `/Applications/Ableton Live 12 Suite.app` missing
- **README** troubleshooting: document that unknown apps are resolved from installed `.app` bundles; aliases still override

## Expected outcome for your example

| Before | After |
|--------|-------|
| `target: Ableton` | `target: Ableton Live` (normalization) |
| `open -a Ableton` fails | `resolve_app` → `/Applications/Ableton Live 12 Suite.app` |
| TTS: "Failed to open Ableton" | TTS: "Opening Ableton Live" + app launches |

## What we are NOT changing

- STT backend (mlx) — transcription was correct
- Rule vs agent routing — explicit `open` prefix path is appropriate
- Ollama agent — not needed for this command class

## Files to touch

| File | Change |
|------|--------|
| [`intent/normalize.py`](intent/normalize.py) | Keep full multi-word target |
| `executors/app_discovery.py` | **New** — scan, index, resolve |
| [`executors/mac.py`](executors/mac.py) | Use resolver + path fallback |
| `config/aliases.py` or similar | Shared alias loader (small refactor) |
| [`tests/test_normalize.py`](tests/test_normalize.py) | Multi-word case |
| `tests/test_app_discovery.py` | **New** — fuzzy match tests |
| [`README.md`](README.md) | Short troubleshooting note |
