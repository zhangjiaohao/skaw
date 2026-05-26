from __future__ import annotations

import json
from typing import Any, Dict

from .registry import SkillRegistry
from .router_client import RouterClient


class SkawAgent:
    """Model-led planner that asks the router model to order skills for a task."""

    def __init__(self, registry: SkillRegistry | None = None, router: RouterClient | None = None) -> None:
        self.registry = registry or SkillRegistry()
        self.router = router or RouterClient()
        self.memory: Dict[str, Any] = {}

    def build_planning_prompt(self, user_request: str) -> str:
        sections = [
            self.registry.system_prompt(),
            f"用户任务：{user_request}",
            "可用工具语义描述：",
            self.registry.semantic_context(),
        ]
        return "\n\n".join(section for section in sections if section).strip()

    def plan(self, user_request: str) -> Dict[str, Any]:
        text = self.router.chat_text(self.build_planning_prompt(user_request))
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1 or end <= start:
            return {"raw_text": text, "tool_sequence": [], "steps": []}
        payload = json.loads(text[start : end + 1])
        payload["raw_text"] = text
        return payload
