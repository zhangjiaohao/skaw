from __future__ import annotations

from typing import Any, Dict, List

from core.model_pool import DEFAULT_MODEL_POOL
from core.tool_protocol import error_result, success_result
from core.yolo_utils import run_yolo_detection

TOOL_NAME = "light_ship_airplane_detector"
DEFAULT_CLASSES = ["ship", "airplane"]
CLASS_ALIASES = {
    "船": "ship",
    "船只": "ship",
    "ship": "ship",
    "飞机": "airplane",
    "airplane": "airplane",
}


def run(args: Dict[str, Any], context: Dict[str, Any] | None = None, models: Any = None) -> Dict[str, Any]:
    image = args.get("image") or args.get("image_path")
    threshold = float(args.get("threshold", 0.5))
    if not image:
        return error_result(tool=TOOL_NAME, error="missing required argument: image")

    allowed_classes = _classes(args.get("classes") or args.get("target_class"))
    pool = models or DEFAULT_MODEL_POOL
    try:
        detections, artifact = run_yolo_detection(
            model=pool.yolo,
            image=str(image),
            allowed_classes=allowed_classes,
            threshold=threshold,
            tool_name=TOOL_NAME,
        )
    except Exception as exc:
        return error_result(tool=TOOL_NAME, error=str(exc), result_type="detections")

    data = {"classes": allowed_classes, "threshold": threshold, "detections": detections}
    counts = {name: 0 for name in allowed_classes}
    for detection in detections:
        counts[detection["class"]] = counts.get(detection["class"], 0) + 1
    text = "检测到" + "、".join(f"{name}:{count}" for name, count in counts.items()) + "。"
    return success_result(tool=TOOL_NAME, result_type="detections", data=data, artifacts=[artifact] if artifact else [], text=text)


def _classes(raw_classes: Any) -> List[str]:
    if raw_classes is None:
        return DEFAULT_CLASSES
    if isinstance(raw_classes, str):
        raw_items = [raw_classes]
    else:
        raw_items = list(raw_classes)
    normalized = []
    for item in raw_items:
        mapped = CLASS_ALIASES.get(str(item), str(item))
        if mapped in DEFAULT_CLASSES and mapped not in normalized:
            normalized.append(mapped)
    return normalized or DEFAULT_CLASSES
