from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List

from .models import ExecutionSpec, SkillSpec


class SkillRegistry:
    """Loads skaw's three-layer skills from the local skills directory."""

    def __init__(self, skills_dir: str | Path = "skills") -> None:
        self.skills_dir = Path(skills_dir)
        self.system_prompt_path = self.skills_dir / "System.md"
        self.skills: Dict[str, SkillSpec] = {}
        self.reload()

    def reload(self) -> None:
        self.skills = {}
        if not self.skills_dir.exists():
            return
        for semantic_path in sorted(self.skills_dir.glob("*/Semantic.md")):
            spec = self._load_semantic(semantic_path)
            self.skills[spec.name] = spec

    def system_prompt(self) -> str:
        if not self.system_prompt_path.exists():
            return ""
        return self.system_prompt_path.read_text(encoding="utf-8").strip()

    def semantic_context(self) -> str:
        chunks = []
        for spec in self.skills.values():
            chunks.append(f"## {spec.display_name} ({spec.name})\n{spec.raw_markdown.strip()}")
        return "\n\n".join(chunks)

    def list_tools(self) -> List[str]:
        return [skill.display_name for skill in self.skills.values()]

    def _load_semantic(self, semantic_path: Path) -> SkillSpec:
        text = semantic_path.read_text(encoding="utf-8")
        data = self._extract_json_block(text)
        execution = data.get("execution", {})
        return SkillSpec(
            name=data.get("name", semantic_path.parent.name),
            display_name=data.get("display_name", semantic_path.parent.name),
            path=semantic_path.parent,
            semantic_path=semantic_path,
            description=data.get("description", ""),
            when_to_use=data.get("when_to_use", []),
            parameters=data.get("parameters", {}),
            returns=data.get("returns", {}),
            execution=ExecutionSpec(
                command=execution.get("command"),
                input_schema=execution.get("input_schema", {}),
                output_schema=execution.get("output_schema", {}),
            ),
            raw_markdown=text,
        )

    @staticmethod
    def _extract_json_block(text: str) -> dict:
        match = re.search(r"```json\s*(.*?)\s*```", text, re.S)
        if not match:
            return {}
        return json.loads(match.group(1))
