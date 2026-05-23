"""Agent tool schemas and execution dispatch."""

from __future__ import annotations

from typing import Any, Callable, Dict, List

from actions.catalog import action_names, canonical_action, planner_actions, tool_schemas
from executors.mac import MacExecutor

TOOL_SCHEMAS: List[Dict[str, Any]] = tool_schemas(planner_actions())
ALLOWED_TOOLS = action_names(planner_actions())

_executor = MacExecutor()


def tools_prompt_block() -> str:
    lines = ["Available tools:"]
    for t in TOOL_SCHEMAS:
        lines.append(f"- {t['name']}: {t['description']} args={t['args']}")
    return "\n".join(lines)


def execute_tool(
    name: str,
    args: Dict[str, Any],
    *,
    listen_fn: Callable[[], str] | None = None,
) -> Dict[str, Any]:
    name = canonical_action(name)
    if name not in ALLOWED_TOOLS:
        return {"ok": False, "error": f"unknown tool: {name}"}

    try:
        if name == "ask_user":
            question = str(args.get("question", ""))
            if not listen_fn:
                return {"ok": False, "error": "ask_user requires listen_fn"}
            answer = _executor.ask_user(question, listen_fn)
            return {"ok": True, "observation": f"user_answer={answer}", "answer": answer}

        intent = {
            "action": name,
            "target": _target_from_args(name, args),
            "args": dict(args),
            "suppress_tts": True,
        }
        ok = _executor.execute(intent)
        return {"ok": ok, "observation": f"{name}({intent['target']})"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def _target_from_args(name: str, args: Dict[str, Any]) -> str:
    if "query" in args:
        return str(args.get("query", ""))
    if "name" in args:
        return str(args.get("name", ""))
    if "url" in args:
        return str(args.get("url", ""))
    if "path" in args:
        return str(args.get("path", ""))
    if "text" in args:
        return str(args.get("text", ""))
    if "level" in args:
        return str(args.get("level", ""))
    if name == "screen_vision":
        return str(args.get("question", ""))
    return ""
