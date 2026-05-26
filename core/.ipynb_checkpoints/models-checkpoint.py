from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class ExecutionSpec:
    command: Optional[str] = None
    input_schema: Dict[str, Any] = field(default_factory=dict)
    output_schema: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SkillSpec:
    name: str
    display_name: str
    path: Path
    semantic_path: Path
    description: str
    when_to_use: List[str] = field(default_factory=list)
    parameters: Dict[str, Any] = field(default_factory=dict)
    returns: Dict[str, Any] = field(default_factory=dict)
    execution: ExecutionSpec = field(default_factory=ExecutionSpec)
    raw_markdown: str = ""


@dataclass
class AgentStep:
    tool: str
    reason: str
    input: Dict[str, Any] = field(default_factory=dict)
    expected_output: str = ""


@dataclass
class AgentPlan:
    task: str
    steps: List[AgentStep]
    raw_text: str = ""
