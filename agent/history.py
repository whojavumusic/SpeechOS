"""In-memory agent conversation and tool results."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class AgentHistory:
    user_requests: List[str] = field(default_factory=list)
    tool_results: List[Dict[str, Any]] = field(default_factory=list)
    clarifications: List[Dict[str, str]] = field(default_factory=list)

    def add_request(self, text: str) -> None:
        self.user_requests.append(text)

    def add_tool_result(self, result: Dict[str, Any]) -> None:
        self.tool_results.append(result)

    def add_clarification(self, question: str, answer: str) -> None:
        self.clarifications.append({"question": question, "answer": answer})

    def snapshot(self) -> Dict[str, Any]:
        return {
            "user_requests": list(self.user_requests),
            "tool_results": list(self.tool_results),
            "clarifications": list(self.clarifications),
        }
