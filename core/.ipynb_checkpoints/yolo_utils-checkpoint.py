from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence

import cv2

CLASS_NAMES = ["airport", "harbor", "airplane", "ship"]


def run_yolo_detection(
    *,
    model: Any,
    image: str,
    allowed_classes: Sequence[str],
    threshold: float = 0.5,
    output_dir: str | Path = "outputs/vis",
    tool_name: str,
) -> tuple[List[Dict[str, Any]], Dict[str, Any] | None]:
    image_path = Path(image)
    if not image_path.exists():
        raise FileNotFoundError(f"image not found: {image_path}")

    result = model.predict(str(image_path), verbose=False)[0]
    detections = _extract_detections(result, allowed_classes=allowed_classes, threshold=threshold)
    artifact = _save_visualization(result, image_path=image_path, output_dir=Path(output_dir), tool_name=tool_name)
    return detections, artifact


def _extract_detections(result: Any, *, allowed_classes: Sequence[str], threshold: float) -> List[Dict[str, Any]]:
    allowed = set(allowed_classes)
    names = _class_names(result)
    boxes = getattr(result, "boxes", None)
    if boxes is None or len(boxes) == 0:
        return []

    detections: List[Dict[str, Any]] = []
    xyxy = boxes.xyxy.cpu().tolist()
    confs = boxes.conf.cpu().tolist()
    classes = boxes.cls.cpu().tolist()
    for box, conf, class_id in zip(xyxy, confs, classes):
        confidence = float(conf)
        if confidence < threshold:
            continue
        class_name = names.get(int(class_id), str(int(class_id)))
        if class_name not in allowed:
            continue
        normalized_box = [round(float(value), 3) for value in box]
        x1, y1, x2, y2 = normalized_box
        detections.append(
            {
                "class": class_name,
                "confidence": round(confidence, 4),
                "box": normalized_box,
                "center": [round((x1 + x2) / 2, 3), round((y1 + y2) / 2, 3)],
            }
        )
    detections.sort(key=lambda item: item["confidence"], reverse=True)
    return detections


def _class_names(result: Any) -> Dict[int, str]:
    names = getattr(result, "names", None) or {}
    if names:
        return {int(key): str(value) for key, value in names.items()}
    return {index: name for index, name in enumerate(CLASS_NAMES)}


def _save_visualization(result: Any, *, image_path: Path, output_dir: Path, tool_name: str) -> Dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{tool_name}_{image_path.stem}.jpg"
    vis_img_bgr = result.plot()
    cv2.imwrite(str(output_path), vis_img_bgr)
    return {
        "kind": "image",
        "role": "visualization",
        "path": str(output_path),
        "mime": "image/jpeg",
    }
