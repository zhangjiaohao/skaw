from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import cv2

from core.model_pool import DEFAULT_MODEL_POOL
from core.tool_protocol import error_result, success_result

TOOL_NAME = "light_harbor_detector"
ALLOWED_CLASSES = ["harbor"]
DEFAULT_IMGSZ = 3280
DEFAULT_CONF = 0.11
DEFAULT_IOU = 0.5
OUTPUT_DIR = Path("outputs/vis")


def run(args: Dict[str, Any], context: Dict[str, Any] | None = None, models: Any = None) -> Dict[str, Any]:
    image = args.get("image") or args.get("image_path")
    conf = float(args.get("conf", args.get("threshold", DEFAULT_CONF)))
    iou = float(args.get("iou", DEFAULT_IOU))
    imgsz = int(args.get("imgsz", DEFAULT_IMGSZ))
    if not image:
        return error_result(tool=TOOL_NAME, error="missing required argument: image")

    image_path = Path(str(image))
    if not image_path.exists():
        return error_result(tool=TOOL_NAME, error=f"image not found: {image_path}", result_type="detections")

    pool = models or DEFAULT_MODEL_POOL
    try:
        results = pool.yolo(str(image_path), imgsz=imgsz, conf=conf, iou=iou, save=False)
        result = results[0]
        detections = _extract_harbor_detections(result)
        artifact = _save_visualization(result, image_path=image_path)
    except Exception as exc:
        return error_result(tool=TOOL_NAME, error=str(exc), result_type="detections")

    data = {"classes": ALLOWED_CLASSES, "threshold": conf, "imgsz": imgsz, "iou": iou, "detections": detections}
    count = len(detections)
    text = f"检测到{count}个港口目标。" if count else "未检测到港口目标。"
    if count:
        text += f"最高置信度{detections[0]['confidence']:.4f}。"
    return success_result(tool=TOOL_NAME, result_type="detections", data=data, artifacts=[artifact] if artifact else [], text=text)


def _extract_harbor_detections(result: Any) -> List[Dict[str, Any]]:
    names = getattr(result, "names", None) or {}
    boxes = getattr(result, "boxes", None)
    if boxes is None or len(boxes) == 0:
        return []

    detections: List[Dict[str, Any]] = []
    xyxy = boxes.xyxy.cpu().tolist()
    confs = boxes.conf.cpu().tolist()
    classes = boxes.cls.cpu().tolist()
    for box, conf, class_id in zip(xyxy, confs, classes):
        class_name = str(names.get(int(class_id), int(class_id)))
        if class_name not in ALLOWED_CLASSES:
            continue
        normalized_box = [round(float(value), 3) for value in box]
        x1, y1, x2, y2 = normalized_box
        detections.append(
            {
                "class": class_name,
                "confidence": round(float(conf), 4),
                "box": normalized_box,
                "center": [round((x1 + x2) / 2, 3), round((y1 + y2) / 2, 3)],
            }
        )
    detections.sort(key=lambda item: item["confidence"], reverse=True)
    return detections


def _save_visualization(result: Any, *, image_path: Path) -> Dict[str, Any]:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_path = OUTPUT_DIR / f"{TOOL_NAME}_{image_path.stem}.jpg"
    annotated_img_bgr = result.plot()
    cv2.imwrite(str(output_path), annotated_img_bgr)
    return {
        "kind": "image",
        "role": "visualization",
        "path": str(output_path),
        "mime": "image/jpeg",
    }
