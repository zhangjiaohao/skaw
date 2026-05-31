from __future__ import annotations

from typing import Any, Dict

from core.model_pool import DEFAULT_MODEL_POOL
from core.sam_utils import run_sam3_text_segmentation
from core.tool_protocol import error_result, success_result

TOOL_NAME = "ship_detector"
PROMPTS = ["ship"]


def run(args: Dict[str, Any], context: Dict[str, Any] | None = None, models: Any = None) -> Dict[str, Any]:
    image = args.get("image") or args.get("image_path")
    if not image:
        return error_result(tool=TOOL_NAME, error="missing required argument: image", result_type="segmentation")
    pool = models or DEFAULT_MODEL_POOL
    try:
        ships, artifact = run_sam3_text_segmentation(
            predictor=pool.sam3_predictor,
            image=str(image),
            prompts=PROMPTS,
            tool_name=TOOL_NAME,
            include_segments=True,
            artifact_role="ship_detection_segmentation_visualization",
        )
    except Exception as exc:
        return error_result(tool=TOOL_NAME, error=str(exc), result_type="segmentation")
    data = {"prompts": PROMPTS, "display_only": False, "ships": ships, "segments": ships}
    return success_result(
        tool=TOOL_NAME,
        result_type="segmentation",
        data=data,
        artifacts=[artifact],
        text=f"完成船只目标检测与分割，得到{len(ships)}个船只候选区域。",
    )
