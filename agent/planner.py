"""Ollama JSON planner for multi-step voice commands."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

from agent.tools import tools_prompt_block

OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "llama3.2:3b")
MAX_STEPS = int(os.environ.get("SPEECHOS_AGENT_MAX_STEPS", "5"))
PLANNER_TIMEOUT_SEC = int(os.environ.get("SPEECHOS_PLANNER_TIMEOUT_SEC", "30"))

SYSTEM_PROMPT = f"""You are Jarvis, a macOS voice assistant planner. Output ONLY valid JSON, no markdown.

{tools_prompt_block()}

Respond with exactly this JSON shape:
{{
  "status": "plan" | "clarify" | "done" | "error",
  "steps": [{{"tool": "<name>", "args": {{}}}}],
  "question": "<only when status is clarify>",
  "summary": "<only when status is done>"
}}

Rules:
- At most {MAX_STEPS} steps per plan.
- Keep spoken summaries short: one or two concise sentences.
- If the user asks a question or makes conversation without asking you to
  change the computer state, use status "done" with empty steps and answer in
  summary.
- If the user asks you to do something on the Mac or web, use tools instead of
  only describing what to do.
- Never use tools to answer a general knowledge question unless the user asks
  you to open, search, play, change, run, or control something.
- Do not narrate your plan or intermediate steps. The app speaks only the final
  summary, or one clarifying question when required.
- Use youtube_search or music_search for vague video/song requests.
- Use ask_user only when disambiguation is required.
- status "done" with empty steps when nothing left to do; include summary.
"""


def _extract_json(text: str) -> Optional[Dict[str, Any]]:
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{[\s\S]*\}", text)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            return None
    return None


def _ollama_chat(
    messages: List[Dict[str, str]], *, timeout: Optional[int] = None
) -> str:
    if timeout is None:
        timeout = PLANNER_TIMEOUT_SEC
    payload = {
        "model": OLLAMA_MODEL,
        "messages": messages,
        "stream": False,
        "format": "json",
    }
    req = urllib.request.Request(
        f"{OLLAMA_HOST}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    return body.get("message", {}).get("content", "")


def prewarm(timeout: int = 10) -> None:
    try:
        _ollama_chat(
            [
                {"role": "system", "content": "Reply with JSON only."},
                {"role": "user", "content": '{"status":"done","steps":[],"summary":"ok"}'},
            ],
            timeout=timeout,
        )
        print("Ollama planner prewarm complete.")
    except Exception as e:
        print(f"Ollama planner prewarm skipped: {e}")


def plan(
    user_text: str,
    history: Dict[str, Any],
    *,
    tool_results: Optional[List[Dict[str, Any]]] = None,
    user_followup: Optional[str] = None,
    timeout: Optional[int] = None,
) -> Dict[str, Any]:
    """Call Ollama and return parsed plan dict.

    Args:
        timeout: Override the default planner timeout in seconds.
    """
    if timeout is None:
        timeout = PLANNER_TIMEOUT_SEC
    user_parts = [f"User request: {user_text}"]
    if _looks_like_non_action_question(user_text):
        user_parts.append(
            "Routing hint: this is a question/conversation. Answer directly "
            'with status "done", no tool steps.'
        )
    if tool_results:
        user_parts.append(f"Tool results: {json.dumps(tool_results)}")
    if user_followup:
        user_parts.append(f"User clarification: {user_followup}")
    if history.get("clarifications"):
        user_parts.append(f"Prior Q&A: {json.dumps(history['clarifications'])}")

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "\n".join(user_parts)},
    ]

    try:
        raw = _ollama_chat(messages, timeout=timeout)
    except TimeoutError as e:
        return {
            "status": "error",
            "steps": [],
            "summary": "",
            "question": "",
            "error": f"Planner timeout after {timeout}s: {e}",
            "timed_out": True,
        }
    except (urllib.error.URLError, json.JSONDecodeError) as e:
        return {
            "status": "error",
            "steps": [],
            "summary": "",
            "question": "",
            "error": f"Ollama unavailable: {e}",
        }

    parsed = _extract_json(raw)
    if not parsed:
        return {
            "status": "error",
            "steps": [],
            "summary": "",
            "question": "",
            "error": f"invalid JSON from model: {raw[:200]}",
        }

    steps = parsed.get("steps") or []
    if len(steps) > MAX_STEPS:
        steps = steps[:MAX_STEPS]
    parsed["steps"] = steps
    parsed.setdefault("status", "error")
    parsed.setdefault("question", "")
    parsed.setdefault("summary", "")
    return parsed


def _looks_like_non_action_question(text: str) -> bool:
    t = text.strip().lower()
    if not t:
        return False
    action_verbs = (
        "open ",
        "close ",
        "run ",
        "search ",
        "search for ",
        "look up ",
        "find ",
        "play ",
        "watch ",
        "set ",
        "take ",
        "send ",
        "call ",
        "text ",
        "install ",
        "delete ",
        "remove ",
    )
    if t.startswith(action_verbs):
        return False
    question_starts = (
        "what ",
        "who ",
        "when ",
        "where ",
        "why ",
        "how ",
        "is ",
        "are ",
        "was ",
        "were ",
        "do ",
        "does ",
        "did ",
        "can ",
        "could ",
        "should ",
        "would ",
        "tell me ",
        "explain ",
        "define ",
    )
    return t.endswith("?") or t.startswith(question_starts)


def parse_plan_response(data: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize plan for tests."""
    status = data.get("status", "error")
    if status not in ("plan", "clarify", "done", "error"):
        status = "error"
    return {
        "status": status,
        "steps": data.get("steps") or [],
        "question": data.get("question", ""),
        "summary": data.get("summary", ""),
        "error": data.get("error", ""),
    }
