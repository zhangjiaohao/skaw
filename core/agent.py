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
        return f"""
{self.registry.system_prompt()}

用户任务：{user_request}

可用工具语义描述：
{self.registry.semantic_context()}

请作为 skaw 主控大模型，按 ReAct 思路规划工具流。现在只规划，不执行。
要求：
1. 全部使用中文。
2. 只使用已列出的工具。
3. 给出工具顺序、每步输入、每步期望输出。
4. 最后输出 JSON：{{"tool_sequence": [...], "steps": [...]}}
""".strip()

    def plan(self, user_request: str) -> Dict[str, Any]:
        text = self.router.chat_text(self.build_planning_prompt(user_request))
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1 or end <= start:
            return {"raw_text": text, "tool_sequence": [], "steps": []}
        payload = json.loads(text[start : end + 1])
        payload["raw_text"] = text
        return payload
