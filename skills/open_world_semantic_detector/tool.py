from __future__ import annotations

from typing import Any, Dict

from core.model_pool import DEFAULT_MODEL_POOL
from core.sam_utils import run_sam3_text_segmentation
from core.tool_protocol import error_result, success_result

TOOL_NAME = "open_world_semantic_detector"


def run(args: Dict[str, Any], context: Dict[str, Any] | None = None, models: Any = None) -> Dict[str, Any]:
    image = args.get("image") or args.get("image_path")
    prompts = _prompts(args)
    if not image:
        return error_result(tool=TOOL_NAME, error="missing required argument: image", result_type="segmentation")
    if not prompts:
        return error_result(tool=TOOL_NAME, error="missing required argument: prompts", result_type="segmentation")
    pool = models or DEFAULT_MODEL_POOL
    try:
        segments, artifact = run_sam3_text_segmentation(
            predictor=pool.sam3_predictor,
            image=str(image),
            prompts=prompts,
            tool_name=TOOL_NAME,
            include_segments=True,
            artifact_role="open_world_segmentation_visualization",
        )
    except Exception as exc:
        return error_result(tool=TOOL_NAME, error=str(exc), result_type="segmentation")
    data = {"prompts": prompts, "display_only": False, "segments": segments}
    return success_result(tool=TOOL_NAME, result_type="segmentation", data=data, artifacts=[artifact], text=f"完成开放词表语义检测/分割，提示词：{', '.join(prompts)}，候选区域{len(segments)}个。")


def _prompts(args: Dict[str, Any]) -> list[str]:
    raw = args.get("prompts") or args.get("text_prompts") or args.get("text_prompt") or args.get("prompt")
    if raw is None:
        return []
    if isinstance(raw, str):
        return [raw]
    return [str(item) for item in raw if str(item).strip()]
