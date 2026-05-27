from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Sequence

import cv2


def run_sam3_text_segmentation(
    *,
    predictor: Any,
    image: str,
    prompts: Sequence[str],
    output_dir: str | Path = "outputs/vis",
    tool_name: str,
    include_segments: bool = True,
    artifact_role: str = "segmentation_visualization",
) -> tuple[List[Dict[str, Any]], Dict[str, Any]]:
    image_path = Path(image)
    if not image_path.exists():
        raise FileNotFoundError(f"image not found: {image_path}")
    if not prompts:
        raise ValueError("prompts must not be empty")

    predictor.set_image(str(image_path))
    results = predictor(text=list(prompts))
    if not results:
        raise RuntimeError("SAM3 returned no results")
    result = results[0]
    segments = _extract_segments(result, prompts=prompts) if include_segments else []
    artifact = _save_visualization(result, image_path=image_path, output_dir=Path(output_dir), tool_name=tool_name, role=artifact_role)
    return segments, artifact


def _extract_segments(result: Any, *, prompts: Sequence[str]) -> List[Dict[str, Any]]:
    boxes = getattr(result, "boxes", None)
    if boxes is None or len(boxes) == 0:
        return []

    names = _class_names(result, prompts)
    xyxy = boxes.xyxy.cpu().tolist()
    confs = boxes.conf.cpu().tolist() if getattr(boxes, "conf", None) is not None else [None] * len(xyxy)
    classes = boxes.cls.cpu().tolist() if getattr(boxes, "cls", None) is not None else [0] * len(xyxy)

    segments: List[Dict[str, Any]] = []
    for box, conf, class_id in zip(xyxy, confs, classes):
        normalized_box = [round(float(value), 3) for value in box]
        x1, y1, x2, y2 = normalized_box
        class_name = names.get(int(class_id), prompts[0] if prompts else str(int(class_id)))
        item: Dict[str, Any] = {
            "class": class_name,
            "box": normalized_box,
            "center": [round((x1 + x2) / 2, 3), round((y1 + y2) / 2, 3)],
        }
        if conf is not None:
            item["confidence"] = round(float(conf), 4)
        segments.append(item)
    segments.sort(key=lambda item: item.get("confidence", 0.0), reverse=True)
    return segments


def _class_names(result: Any, prompts: Sequence[str]) -> Dict[int, str]:
    names = getattr(result, "names", None) or {}
    if isinstance(names, dict) and names:
        return {int(key): str(value) for key, value in names.items()}
    if isinstance(names, (list, tuple)) and names:
        return {index: str(value) for index, value in enumerate(names)}
    return {index: prompt for index, prompt in enumerate(prompts)}


def _save_visualization(result: Any, *, image_path: Path, output_dir: Path, tool_name: str, role: str) -> Dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{tool_name}_{image_path.stem}.jpg"
    vis_img_bgr = result.plot()
    cv2.imwrite(str(output_path), vis_img_bgr)
    return {
        "kind": "image",
        "role": role,
        "path": str(output_path),
        "mime": "image/jpeg",
    }
