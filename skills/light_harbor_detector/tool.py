from __future__ import annotations

from typing import Any, Dict

from core.model_pool import DEFAULT_MODEL_POOL
from core.tool_protocol import error_result, success_result
from core.yolo_utils import run_yolo_detection

TOOL_NAME = "light_harbor_detector"
ALLOWED_CLASSES = ["harbor"]


def run(args: Dict[str, Any], context: Dict[str, Any] | None = None, models: Any = None) -> Dict[str, Any]:
    image = args.get("image") or args.get("image_path")
    threshold = float(args.get("threshold", 0.5))
    if not image:
        return error_result(tool=TOOL_NAME, error="missing required argument: image")

    pool = models or DEFAULT_MODEL_POOL
    try:
        detections, artifact = run_yolo_detection(
            model=pool.yolo,
            image=str(image),
            allowed_classes=ALLOWED_CLASSES,
            threshold=threshold,
            tool_name=TOOL_NAME,
        )
    except Exception as exc:
        return error_result(tool=TOOL_NAME, error=str(exc), result_type="detections")

    data = {"classes": ALLOWED_CLASSES, "threshold": threshold, "detections": detections}
    count = len(detections)
    text = f"检测到{count}个港口目标。" if count else "未检测到港口目标。"
    if count:
        text += f"最高置信度{detections[0]['confidence']:.4f}。"
    return success_result(tool=TOOL_NAME, result_type="detections", data=data, artifacts=[artifact] if artifact else [], text=text)
