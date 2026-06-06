from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import cv2
import numpy as np

from core.model_pool import DEFAULT_MODEL_POOL
from core.tool_protocol import error_result, success_result

TOOL_NAME = "detection_evaluation"
PROMPTS = ["island"]
SAM3_CONF = 0.24
OUTPUT_DIR = Path("outputs/vis")

SHIP_COLOR_BGR = (40, 210, 80)
ISLAND_COLOR_BGR = (0, 200, 255)
INVALID_SHIP_COLOR_BGR = (0, 0, 255)
ISLAND_ALPHA = 0.42
SHIP_ISLAND_RATIO_THRESHOLD = 0.35


def run(args: Dict[str, Any], context: Dict[str, Any] | None = None, models: Any = None) -> Dict[str, Any]:
    image = args.get("image") or args.get("image_path")
    if not image and context:
        image = context.get("input")
    if not image:
        return error_result(tool=TOOL_NAME, error="missing required argument: image", result_type="evaluation")

    image_path = Path(str(image))
    if not image_path.exists():
        return error_result(tool=TOOL_NAME, error=f"image not found: {image_path}", result_type="evaluation")

    ships = _ships_from_context(context)
    image_bgr = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if image_bgr is None:
        return error_result(tool=TOOL_NAME, error=f"failed to read image: {image_path}", result_type="evaluation")

    pool = models or DEFAULT_MODEL_POOL
    predictor = pool.sam3_predictor
    old_conf = _set_predictor_conf(predictor, SAM3_CONF)
    try:
        predictor.set_image(str(image_path))
        island_results = predictor(text=PROMPTS)
        island_mask = _extract_binary_mask(island_results, image_bgr.shape)
    except Exception as exc:
        return error_result(tool=TOOL_NAME, error=str(exc), result_type="evaluation")
    finally:
        _restore_predictor_conf(old_conf)

    islands = _extract_island_regions(island_mask)
    valid_ships, invalid_ships = _split_ships_by_island_mask(ships, island_mask)
    base_bgr, preserve_ship_visual = _visual_base_image(image_path, context, expected_shape=image_bgr.shape)
    artifact = _save_evaluation_visualization(
        image_bgr=base_bgr,
        image_path=image_path,
        valid_ships=valid_ships,
        invalid_ships=invalid_ships,
        island_mask=island_mask,
        preserve_ship_visual=preserve_ship_visual,
    )
    data = {
        "prompts": PROMPTS,
        "conf": SAM3_CONF,
        "source_tool": "ship_detector",
        "ships": valid_ships,
        "segments": valid_ships,
        "valid_ships": valid_ships,
        "invalid_ships": invalid_ships,
        "islands": islands,
        "island_mask_pixels": int(island_mask.sum()),
        "filtered_invalid_count": len(invalid_ships),
    }
    text = (
        f"检测评估完成：继承船只检测候选{len(ships)}个，仅额外使用SAM3复核island掩码；"
        f"剔除落入island内的异常船只{len(invalid_ships)}个，保留可信水面船只{len(valid_ships)}个。"
    )
    return success_result(tool=TOOL_NAME, result_type="evaluation", data=data, artifacts=[artifact], text=text)


def _extract_binary_mask(result_list: Any, target_shape: tuple[int, ...]) -> np.ndarray:
    h, w = target_shape[:2]
    combined = np.zeros((h, w), dtype=np.uint8)
    if not result_list:
        return combined
    result = result_list[0]
    masks = getattr(result, "masks", None)
    data = getattr(masks, "data", None) if masks is not None else None
    if data is None:
        return combined
    masks_data = data.cpu().numpy()
    for mask in masks_data:
        if mask.shape != (h, w):
            mask = cv2.resize(mask, (w, h), interpolation=cv2.INTER_NEAREST)
        combined = np.logical_or(combined, mask > 0.5).astype(np.uint8)
    return combined


def _ships_from_context(context: Dict[str, Any] | None) -> List[Dict[str, Any]]:
    if not context:
        return []
    ship_result = (context.get("results") or {}).get("ship_detector") or {}
    data = ship_result.get("data") or {}
    ships = data.get("ships") or data.get("segments") or []
    return [dict(item) for item in ships if isinstance(item, dict) and _box_from_item(item)]


def _visual_base_image(
    image_path: Path,
    context: Dict[str, Any] | None,
    *,
    expected_shape: tuple[int, ...],
) -> tuple[np.ndarray, bool]:
    if context:
        ship_result = (context.get("results") or {}).get("ship_detector") or {}
        for artifact in ship_result.get("artifacts") or []:
            path = artifact.get("path")
            if not path:
                continue
            image = cv2.imread(str(path), cv2.IMREAD_COLOR)
            if image is not None and image.shape[:2] == expected_shape[:2]:
                return image, True
    image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if image is None:
        raise FileNotFoundError(f"failed to read image: {image_path}")
    return image, False


def _split_ships_by_island_mask(
    ships: List[Dict[str, Any]],
    island_mask: np.ndarray,
) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    valid: List[Dict[str, Any]] = []
    invalid: List[Dict[str, Any]] = []
    for ship in ships:
        box = _box_from_item(ship)
        if not box:
            continue
        ratio = _mask_ratio_in_box(island_mask, box)
        center_inside = _center_in_mask(island_mask, box)
        item = dict(ship)
        item["island_overlap_ratio"] = round(ratio, 4)
        if center_inside or ratio >= SHIP_ISLAND_RATIO_THRESHOLD:
            item["evaluation"] = "invalid_inside_island"
            invalid.append(item)
        else:
            item["evaluation"] = "valid_water_ship"
            valid.append(item)
    return valid, invalid


def _mask_ratio_in_box(mask: np.ndarray, box: list[float]) -> float:
    h, w = mask.shape[:2]
    x1, y1, x2, y2 = _clip_box(box, w=w, h=h)
    if x2 <= x1 or y2 <= y1:
        return 0.0
    crop = mask[y1:y2, x1:x2]
    if crop.size == 0:
        return 0.0
    return float(crop.sum()) / float(crop.size)


def _center_in_mask(mask: np.ndarray, box: list[float]) -> bool:
    h, w = mask.shape[:2]
    cx = int(round((box[0] + box[2]) / 2))
    cy = int(round((box[1] + box[3]) / 2))
    if cx < 0 or cy < 0 or cx >= w or cy >= h:
        return False
    return bool(mask[cy, cx])


def _extract_island_regions(mask: np.ndarray) -> List[Dict[str, Any]]:
    contours, _hierarchy = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    regions: List[Dict[str, Any]] = []
    for contour in contours:
        area = float(cv2.contourArea(contour))
        if area <= 0:
            continue
        x, y, w, h = cv2.boundingRect(contour)
        regions.append(
            {
                "class": "island",
                "box": [round(float(x), 3), round(float(y), 3), round(float(x + w), 3), round(float(y + h), 3)],
                "center": [round(float(x + w / 2), 3), round(float(y + h / 2), 3)],
                "mask_pixels": int(mask[y : y + h, x : x + w].sum()),
                "area": round(area, 3),
            }
        )
    regions.sort(key=lambda item: int(item.get("mask_pixels") or 0), reverse=True)
    return regions


def _save_evaluation_visualization(
    *,
    image_bgr: np.ndarray,
    image_path: Path,
    valid_ships: List[Dict[str, Any]],
    invalid_ships: List[Dict[str, Any]],
    island_mask: np.ndarray,
    preserve_ship_visual: bool,
) -> Dict[str, Any]:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_path = OUTPUT_DIR / f"{TOOL_NAME}_{image_path.stem}.jpg"

    annotated = image_bgr.copy()
    mask = island_mask.astype(bool)
    if mask.any():
        island_layer = np.zeros_like(annotated)
        island_layer[mask] = ISLAND_COLOR_BGR
        annotated[mask] = (
            annotated[mask].astype(np.float32) * (1.0 - ISLAND_ALPHA)
            + island_layer[mask].astype(np.float32) * ISLAND_ALPHA
        ).astype(np.uint8)

    if not preserve_ship_visual:
        for ship in valid_ships:
            _draw_box(annotated, ship, color=SHIP_COLOR_BGR, label="ship")
    for ship in invalid_ships:
        _draw_box(annotated, ship, color=INVALID_SHIP_COLOR_BGR, label="ship in island")

    _draw_legend(annotated)
    cv2.imwrite(str(output_path), annotated)
    return {
        "kind": "image",
        "role": "detection_evaluation_visualization",
        "path": str(output_path),
        "mime": "image/jpeg",
    }


def _draw_box(image: np.ndarray, item: Dict[str, Any], *, color: tuple[int, int, int], label: str) -> None:
    box = _box_from_item(item)
    if not box:
        return
    h, w = image.shape[:2]
    x1, y1, x2, y2 = _clip_box(box, w=w, h=h)
    cv2.rectangle(image, (x1, y1), (x2, y2), color, 2)
    confidence = item.get("confidence")
    text = f"{label} {float(confidence):.2f}" if confidence is not None else label
    text_y = max(14, y1 - 5)
    cv2.putText(image, text, (x1, text_y), cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1, cv2.LINE_AA)


def _draw_legend(image: np.ndarray) -> None:
    items = [
        ("ship", SHIP_COLOR_BGR),
        ("island", ISLAND_COLOR_BGR),
        ("ship in island", INVALID_SHIP_COLOR_BGR),
    ]
    x = max(8, image.shape[1] - 190)
    y = max(24, image.shape[0] - 82)
    cv2.rectangle(image, (x - 8, y - 20), (image.shape[1] - 8, image.shape[0] - 8), (15, 15, 15), -1)
    for index, (label, color) in enumerate(items):
        yy = y + index * 22
        cv2.rectangle(image, (x, yy - 11), (x + 14, yy + 3), color, -1)
        cv2.putText(image, label, (x + 22, yy), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (235, 235, 235), 1, cv2.LINE_AA)


def _box_from_item(item: Dict[str, Any]) -> list[float] | None:
    box = item.get("box")
    if not isinstance(box, list) or len(box) != 4:
        return None
    try:
        x1, y1, x2, y2 = [float(value) for value in box]
    except (TypeError, ValueError):
        return None
    if x2 <= x1 or y2 <= y1:
        return None
    return [x1, y1, x2, y2]


def _clip_box(box: list[float], *, w: int, h: int) -> tuple[int, int, int, int]:
    x1 = max(0, min(w, int(np.floor(box[0]))))
    y1 = max(0, min(h, int(np.floor(box[1]))))
    x2 = max(0, min(w, int(np.ceil(box[2]))))
    y2 = max(0, min(h, int(np.ceil(box[3]))))
    return x1, y1, x2, y2


def _set_predictor_conf(predictor: Any, conf: float) -> list[tuple[Any, str, Any]]:
    changed: list[tuple[Any, str, Any]] = []
    args = getattr(predictor, "args", None)
    if args is not None and hasattr(args, "conf"):
        changed.append((args, "conf", getattr(args, "conf")))
        setattr(args, "conf", conf)

    overrides = getattr(predictor, "overrides", None)
    if isinstance(overrides, dict) and "conf" in overrides:
        changed.append((overrides, "conf", overrides.get("conf")))
        overrides["conf"] = conf
    return changed


def _restore_predictor_conf(changed: list[tuple[Any, str, Any]]) -> None:
    for target, key, value in reversed(changed):
        if isinstance(target, dict):
            target[key] = value
        else:
            setattr(target, key, value)
