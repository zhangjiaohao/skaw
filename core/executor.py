from __future__ import annotations

import importlib
import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, Mapping

from .registry import SkillRegistry
from .tool_protocol import ToolResult, error_result


DISPLAY_NAME_TO_NAME = {
    "图像信息分析工具": "image_info_analyzer",
    "船只检测工具": "ship_detector",
    "轻量港口检测工具": "light_harbor_detector",
    "轻量船机检测工具": "light_ship_airplane_detector",
    "目标分割工具": "segmenter",
    "检测评估": "detection_evaluation",
    "检测评估工具": "detection_evaluation",
    "图像理解工具": "image_understanding",
    "轻量图像理解工具": "light_image_understanding",
    "船只运动状态识别工具": "ship_motion_state",
    "图像切割工具": "image_cropper",
    "情报生成工具": "intelligence_generation",
    "开放世界语义检测工具": "open_world_semantic_detector",
}


@dataclass
class ExecutionContext:
    input_image: str
    results: Dict[str, ToolResult] = field(default_factory=dict)
    text_context: List[str] = field(default_factory=list)

    def as_public_dict(self) -> Dict[str, Any]:
        return {
            "input": self.input_image,
            "results": self.results,
            "text_context": "\n".join(self.text_context),
        }


class ToolExecutor:
    """Executes compact router plans of the form {"c": [["tool", {"arg": "$ref"}]]}."""

    _TOKEN_RE = re.compile(r"([^\.\[\]]+)|\[(\d+)\]")

    def __init__(self, registry: SkillRegistry | None = None, models: Any = None) -> None:
        self.registry = registry or SkillRegistry()
        self.models = models

    def execute(
        self,
        plan: Mapping[str, Any],
        *,
        input_image: str,
        initial_results: Mapping[str, ToolResult] | None = None,
        initial_text_context: List[str] | None = None,
    ) -> Dict[str, Any]:
        context = None
        for event in self.execute_iter(
            plan,
            input_image=input_image,
            initial_results=initial_results,
            initial_text_context=initial_text_context,
        ):
            context = event["context"]
        if context is None:
            return ExecutionContext(input_image=input_image).as_public_dict()
        return context

    def execute_iter(
        self,
        plan: Mapping[str, Any],
        *,
        input_image: str,
        initial_results: Mapping[str, ToolResult] | None = None,
        initial_text_context: List[str] | None = None,
    ) -> Iterator[Dict[str, Any]]:
        context = ExecutionContext(
            input_image=input_image,
            results=dict(initial_results or {}),
            text_context=list(initial_text_context or []),
        )
        calls = plan.get("c")
        if not isinstance(calls, list):
            raise ValueError('plan must contain a list field named "c"')

        for index, call in enumerate(calls):
            tool_name, raw_args = self._parse_call(call, index)
            args = self._resolve_value(raw_args, context)
            cached = tool_name in context.results
            if cached:
                result = context.results[tool_name]
            else:
                result = self._run_tool(tool_name, args, context)
                context.results[tool_name] = result
            if not cached and result.get("text"):
                context.text_context.append(f"[{tool_name}] {result['text']}")
            public_context = context.as_public_dict()
            yield {
                "index": index + 1,
                "tool": tool_name,
                "args": args,
                "result": result,
                "context": public_context,
                "cached": cached,
            }
            if not result.get("ok"):
                break

    def _parse_call(self, call: Any, index: int) -> tuple[str, Dict[str, Any]]:
        if not isinstance(call, list) or len(call) != 2:
            raise ValueError(f"call #{index} must be [tool_name, args]")
        raw_tool, raw_args = call
        if not isinstance(raw_tool, str):
            raise ValueError(f"call #{index} tool name must be a string")
        if not isinstance(raw_args, dict):
            raise ValueError(f"call #{index} args must be an object")
        tool_name = DISPLAY_NAME_TO_NAME.get(raw_tool, raw_tool)
        return tool_name, raw_args

    def _run_tool(self, tool_name: str, args: Dict[str, Any], context: ExecutionContext) -> ToolResult:
        if tool_name not in self.registry.skills and tool_name not in DISPLAY_NAME_TO_NAME.values():
            return error_result(tool=tool_name, error=f"unknown tool: {tool_name}")
        try:
            module = importlib.import_module(f"skills.{tool_name}.tool")
        except ModuleNotFoundError as exc:
            return error_result(tool=tool_name, error=f"tool implementation not found: {exc}")
        if not hasattr(module, "run"):
            return error_result(tool=tool_name, error=f"tool has no run() function: {tool_name}")
        try:
            result = module.run(args, context.as_public_dict(), self.models)
        except Exception as exc:
            return error_result(tool=tool_name, error=str(exc))
        if not isinstance(result, dict):
            return error_result(tool=tool_name, error=f"tool returned non-object result: {type(result).__name__}")
        return result

    def _resolve_value(self, value: Any, context: ExecutionContext) -> Any:
        if isinstance(value, str) and value.startswith("$"):
            return self._resolve_reference(value, context)
        if isinstance(value, list):
            return [self._resolve_value(item, context) for item in value]
        if isinstance(value, dict):
            return {key: self._resolve_value(item, context) for key, item in value.items()}
        return value

    def _resolve_reference(self, reference: str, context: ExecutionContext) -> Any:
        if reference == "$input":
            return context.input_image
        if reference == "$text_context":
            return "\n".join(context.text_context)

        path = reference[1:]
        first, _, rest = path.partition(".")
        tool_name = DISPLAY_NAME_TO_NAME.get(first, first)
        if tool_name not in context.results:
            raise KeyError(f"reference points to missing tool result: {reference}")
        current: Any = context.results[tool_name]
        if not rest:
            return current
        for token in self._path_tokens(rest):
            if isinstance(token, int):
                current = current[token]
            else:
                current = current[token]
        return current

    def _path_tokens(self, path: str) -> List[str | int]:
        tokens: List[str | int] = []
        for part in path.split("."):
            for match in self._TOKEN_RE.finditer(part):
                name, index = match.groups()
                tokens.append(int(index) if index is not None else name)
        return tokens
