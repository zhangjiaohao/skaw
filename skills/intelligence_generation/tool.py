from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from core.model_pool import DEFAULT_MODEL_POOL
from core.router_client import RouterClient
from core.tool_protocol import error_result, success_result

TOOL_NAME = "intelligence_generation"
DEFAULT_FORMAT = "中文情报结论、可信度及限制条件"


def run(args: Dict[str, Any], context: Dict[str, Any] | None = None, models: Any = None) -> Dict[str, Any]:
    image = args.get("image") or args.get("image_path")
    inputs = args.get("inputs") or args.get("analysis_results") or args.get("validated_findings")
    output_format = str(args.get("format") or args.get("output_format") or DEFAULT_FORMAT)
    max_tokens = int(args.get("max_tokens", 2048))
    temperature = float(args.get("temperature", 0.2))

    if inputs is None and context:
        inputs = context.get("text_context", "")
    if not image:
        return error_result(tool=TOOL_NAME, error="missing required argument: image", result_type="intelligence")
    if inputs is None or str(inputs).strip() == "":
        return error_result(tool=TOOL_NAME, error="missing required argument: inputs", result_type="intelligence")

    image_path = Path(str(image))
    if not image_path.exists():
        return error_result(tool=TOOL_NAME, error=f"image not found: {image_path}", result_type="intelligence")

    prompt = _build_prompt(inputs, output_format)
    try:
        client = _router_client(models)
        report = client.chat_vision(image_path, prompt, max_tokens=max_tokens, temperature=temperature)
    except Exception as exc:
        return error_result(tool=TOOL_NAME, error=str(exc), result_type="intelligence")

    data = {
        "image": str(image_path),
        "input_summary": _stringify(inputs),
        "output_format": output_format,
        "report": report,
    }
    return success_result(tool=TOOL_NAME, result_type="intelligence", data=data, text=report)


def _build_prompt(inputs: Any, output_format: str) -> str:
    return (
        "你是遥感情报分析助手。请只基于给定图像和工具输出文字生成情报，不要编造不可见细节。\n"
        f"输出格式要求：{output_format}\n\n"
        "工具输出文字：\n"
        f"{_stringify(inputs)}\n\n"
        "请给出简洁中文情报结论，并明确可信度和限制条件。"
    )


def _stringify(value: Any) -> str:
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, indent=2)


def _router_client(models: Any) -> RouterClient:
    if models is not None and hasattr(models, "router_client"):
        return models.router_client
    return DEFAULT_MODEL_POOL.router_client
