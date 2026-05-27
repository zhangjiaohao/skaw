from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

from core.model_pool import DEFAULT_MODEL_POOL
from core.router_client import RouterClient
from core.tool_protocol import error_result, success_result

TOOL_NAME = "image_understanding"
DEFAULT_PROMPT = "请用中文描述图像中的关键目标、场景布局和与任务相关的可见证据。"


def run(args: Dict[str, Any], context: Dict[str, Any] | None = None, models: Any = None) -> Dict[str, Any]:
    image = args.get("image") or args.get("image_path")
    prompt = str(args.get("prompt") or args.get("task") or DEFAULT_PROMPT)
    max_tokens = int(args.get("max_tokens", 2048))
    temperature = float(args.get("temperature", 0.2))
    if not image:
        return error_result(tool=TOOL_NAME, error="missing required argument: image", result_type="text")

    image_path = Path(str(image))
    if not image_path.exists():
        return error_result(tool=TOOL_NAME, error=f"image not found: {image_path}", result_type="text")

    try:
        client = _router_client(models)
        answer = client.chat_vision(image_path, prompt, max_tokens=max_tokens, temperature=temperature)
    except Exception as exc:
        return error_result(tool=TOOL_NAME, error=str(exc), result_type="text")

    data = {
        "image": str(image_path),
        "prompt": prompt,
        "answer": answer,
    }
    return success_result(tool=TOOL_NAME, result_type="text", data=data, text=answer)


def _router_client(models: Any) -> RouterClient:
    if models is not None and hasattr(models, "router_client"):
        return models.router_client
    return DEFAULT_MODEL_POOL.router_client
