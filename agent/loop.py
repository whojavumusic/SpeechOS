"""Execute agent plan loop with replan and clarification caps."""

from __future__ import annotations

import os
import time
from typing import Callable, List, Optional

from agent.heuristic import try_heuristic_plan
from agent.history import AgentHistory
from agent.planner import _looks_like_non_action_question, parse_plan_response, plan
from agent.tools import execute_tool
from tts import speak

MAX_REPLAN = int(os.environ.get("SPEECHOS_AGENT_MAX_REPLAN", "2"))
MAX_CLARIFY = int(os.environ.get("SPEECHOS_AGENT_MAX_CLARIFY", "2"))


def run_agent_loop(
    user_text: str,
    history: AgentHistory,
    listen_fn: Callable[[], str],
) -> bool:
    history.add_request(user_text)
    clarifications_used = 0
    replans = 0
    tool_results: List[dict] = []
    followup: Optional[str] = None

    while replans <= MAX_REPLAN:
        raw_plan = plan(
            user_text,
            history.snapshot(),
            tool_results=tool_results or None,
            user_followup=followup,
        )
        parsed = parse_plan_response(raw_plan)
        status = parsed["status"]

        if status == "error":
            # Check if this was a timeout - use heuristic fallback immediately
            timed_out = raw_plan.get("timed_out", False)
            if timed_out:
                print(f"Agent: planner timed out, trying heuristic fallback")
                fallback = try_heuristic_plan(user_text)
                if fallback:
                    parsed = parse_plan_response(fallback)
                    status = parsed["status"]
                    print("Agent: using heuristic fallback plan after timeout")
                else:
                    speak("I'm having trouble processing that. Let me try a simpler approach.", after=True)
                    fallback = try_heuristic_plan(user_text)
                    if fallback:
                        parsed = parse_plan_response(fallback)
                        status = parsed["status"]
                    else:
                        speak("I couldn't figure out what to do. Can you rephrase?", after=True)
                        return False
            else:
                fallback = try_heuristic_plan(user_text)
                if fallback:
                    parsed = parse_plan_response(fallback)
                    status = parsed["status"]
                    print("Agent: using heuristic fallback plan")
                else:
                    msg = parsed.get("error") or "I could not plan that request."
                    speak(msg, after=True)
                    print(f"Agent error: {msg}")
                    return False

        if status == "clarify":
            if clarifications_used >= MAX_CLARIFY:
                speak("I'll do my best with what I have.", after=True)
                status = "plan"
            else:
                question = parsed.get("question") or "Can you clarify?"
                speak(question)
                answer = listen_fn()
                if not answer:
                    speak("I didn't catch that.", after=True)
                    return False
                history.add_clarification(question, answer)
                followup = answer
                clarifications_used += 1
                replans += 1
                continue

        if status == "done":
            summary = parsed.get("summary") or "Done."
            speak(summary, after=True)
            return True

        if status == "plan":
            steps = parsed.get("steps") or []
            if steps and _looks_like_non_action_question(user_text):
                summary = parsed.get("summary", "")
                if not summary or "plan" in summary.lower():
                    summary = (
                        "I can't inspect your phone directly from here. Ask me to "
                        "search the web or open a specific app when you want action."
                    )
                speak(summary, after=True)
                return True
            if not steps:
                speak(parsed.get("summary") or "Nothing to do.", after=True)
                return True

            batch_results = []
            for step in steps:
                tool = step.get("tool", "")
                args = step.get("args") or {}
                if tool == "say":
                    print("Tool say: skipped intermediate narration")
                    continue
                if tool == "ask_user":
                    t_tool = time.perf_counter()
                    result = execute_tool(tool, args, listen_fn=listen_fn)
                else:
                    t_tool = time.perf_counter()
                    result = execute_tool(tool, args)
                result["tool_ms"] = round((time.perf_counter() - t_tool) * 1000, 1)
                history.add_tool_result(result)
                batch_results.append(result)
                print(f"Tool {tool}: {result}")

            tool_results.extend(batch_results)
            if all(r.get("ok") for r in batch_results):
                speak(parsed.get("summary") or "Done.", after=True)
                return True
            replans += 1
            followup = None
            continue

        speak("I didn't understand.", after=True)
        return False

    speak("I couldn't complete that after several tries.", after=True)
    return False
