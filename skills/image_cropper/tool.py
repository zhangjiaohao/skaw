from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Tuple

from PIL import Image

from core.tool_protocol import error_result, success_result

TOOL_NAME = "image_cropper"
DEFAULT_OUTPUT_DIR = Path("outputs/crops")
DEFAULT_CROP_SIZE = 1024


def run(args: Dict[str, Any], context: Dict[str, Any] | None = None, models: Any = None) -> Dict[str, Any]:
    image = args.get("image") or args.get("image_path")
    raw_box = args.get("box") or args.get("crop_box")
    crop_size = int(args.get("crop_size", args.get("size", DEFAULT_CROP_SIZE)))
    if not image:
        return error_result(tool=TOOL_NAME, error="missing required argument: image")
    if crop_size <= 0:
        return error_result(tool=TOOL_NAME, error="crop_size must be a positive integer")

    image_path = Path(str(image))
    if not image_path.exists():
        return error_result(tool=TOOL_NAME, error=f"image not found: {image_path}")

    try:
        with Image.open(image_path) as img:
            source_box, mode = _select_crop_box(raw_box, img.width, img.height, crop_size, args, context)
            cropped = img.crop(tuple(source_box))
            padded = False
            if cropped.width != crop_size or cropped.height != crop_size:
                cropped = _pad_to_size(cropped, crop_size)
                padded = True

            output_path = _output_path(args, image_path, source_box, crop_size)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            save_kwargs: Dict[str, Any] = {}
            if output_path.suffix.lower() in {".jpg", ".jpeg"} and cropped.mode not in {"RGB", "L"}:
                cropped = cropped.convert("RGB")
            if output_path.suffix.lower() in {".jpg", ".jpeg"}:
                save_kwargs["quality"] = 95
            cropped.save(output_path, **save_kwargs)
            data = {
                "source_image": str(image_path),
                "crop_box": source_box,
                "crop_size": crop_size,
                "width": cropped.width,
                "height": cropped.height,
                "selection_mode": mode,
                "padded": padded,
            }
    except Exception as exc:
        return error_result(tool=TOOL_NAME, error=str(exc))

    artifact = {
        "kind": "image",
        "role": "crop",
        "path": str(output_path),
        "mime": _mime_for(output_path),
    }
    text = f"已按{mode}裁剪固定{crop_size}x{crop_size}局部图，源图区域{source_box}，输出{output_path}。"
    return success_result(tool=TOOL_NAME, result_type="image", data=data, artifacts=[artifact], text=text)


def _select_crop_box(
    raw_box: Any,
    width: int,
    height: int,
    crop_size: int,
    args: Mapping[str, Any],
    context: Mapping[str, Any] | None,
) -> Tuple[List[int], str]:
    direction = _direction(args.get("direction") or args.get("region") or args.get("area"))
    if raw_box is not None:
        focus_box = _normalize_box(raw_box, width, height)
        inferred_direction = direction or _direction_from_region_box(focus_box, width, height)
        if inferred_direction:
            return _anchored_crop(inferred_direction, width, height, crop_size), inferred_direction
        return _crop_around_box(focus_box, width, height, crop_size), "box_center"

    inferred = _infer_from_context(context, width, height, crop_size)
    if inferred is not None:
        return inferred

    fallback = direction or "southwest"
    return _anchored_crop(fallback, width, height, crop_size), fallback


def _infer_from_context(context: Mapping[str, Any] | None, width: int, height: int, crop_size: int) -> Tuple[List[int], str] | None:
    if not context:
        return None

    results = context.get("results") or {}
    harbor_result = results.get("light_harbor_detector") or {}
    harbor_data = harbor_result.get("data") or {}
    detections = harbor_data.get("detections") or []
    harbor_box = _southwestmost_box(detections, height)
    if harbor_box is not None:
        return _crop_around_box(harbor_box, width, height, crop_size), "southwest_harbor"

    info_result = results.get("image_info_analyzer") or {}
    info_data = info_result.get("data") or {}
    southwest = ((info_data.get("regions") or {}).get("southwest"))
    if southwest is not None:
        focus_box = _normalize_box(southwest, width, height)
        direction = _direction_from_region_box(focus_box, width, height) or "southwest"
        return _anchored_crop(direction, width, height, crop_size), direction

    return None


def _southwestmost_box(detections: Any, image_height: int) -> List[int] | None:
    if not isinstance(detections, list):
        return None
    boxes: list[List[int]] = []
    for item in detections:
        if not isinstance(item, Mapping):
            continue
        if item.get("class") not in {None, "harbor"}:
            continue
        box = item.get("box")
        if not box or len(box) != 4:
            continue
        boxes.append([int(round(float(value))) for value in box])
    if not boxes:
        return None

    def distance_to_southwest(box: List[int]) -> float:
        x1, y1, x2, y2 = box
        center_x = (x1 + x2) / 2
        center_y = (y1 + y2) / 2
        return center_x * center_x + (image_height - center_y) * (image_height - center_y)

    return min(boxes, key=distance_to_southwest)


def _normalize_box(raw_box: Any, width: int, height: int) -> List[int]:
    if not isinstance(raw_box, Iterable) or isinstance(raw_box, (str, bytes)):
        raise ValueError("box must be [x1, y1, x2, y2]")
    values = [int(round(float(item))) for item in raw_box]
    if len(values) != 4:
        raise ValueError("box must contain exactly 4 numbers")
    x1, y1, x2, y2 = values
    x1 = max(0, min(width, x1))
    x2 = max(0, min(width, x2))
    y1 = max(0, min(height, y1))
    y2 = max(0, min(height, y2))
    if x2 <= x1 or y2 <= y1:
        raise ValueError(f"invalid crop box after clipping: {[x1, y1, x2, y2]}")
    return [x1, y1, x2, y2]


def _direction(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip().lower()
    aliases = {
        "西南": "southwest",
        "左下": "southwest",
        "sw": "southwest",
        "southwest": "southwest",
        "东南": "southeast",
        "右下": "southeast",
        "se": "southeast",
        "southeast": "southeast",
        "西北": "northwest",
        "左上": "northwest",
        "nw": "northwest",
        "northwest": "northwest",
        "东北": "northeast",
        "右上": "northeast",
        "ne": "northeast",
        "northeast": "northeast",
        "中心": "center",
        "中央": "center",
        "center": "center",
    }
    return aliases.get(text)


def _direction_from_region_box(box: List[int], width: int, height: int) -> str | None:
    x1, y1, x2, y2 = box
    mid_x = width // 2
    mid_y = height // 2
    if x1 <= 0 and y2 >= height and x2 <= mid_x + 2 and y1 >= mid_y - 2:
        return "southwest"
    if x2 >= width and y2 >= height and x1 >= mid_x - 2 and y1 >= mid_y - 2:
        return "southeast"
    if x1 <= 0 and y1 <= 0 and x2 <= mid_x + 2 and y2 <= mid_y + 2:
        return "northwest"
    if x2 >= width and y1 <= 0 and x1 >= mid_x - 2 and y2 <= mid_y + 2:
        return "northeast"
    return None


def _anchored_crop(direction: str, width: int, height: int, crop_size: int) -> List[int]:
    crop_w = min(crop_size, width)
    crop_h = min(crop_size, height)
    if direction == "southwest":
        x1, y1 = 0, height - crop_h
    elif direction == "southeast":
        x1, y1 = width - crop_w, height - crop_h
    elif direction == "northwest":
        x1, y1 = 0, 0
    elif direction == "northeast":
        x1, y1 = width - crop_w, 0
    else:
        x1 = (width - crop_w) // 2
        y1 = (height - crop_h) // 2
    return [x1, y1, x1 + crop_w, y1 + crop_h]


def _crop_around_box(box: List[int], width: int, height: int, crop_size: int) -> List[int]:
    crop_w = min(crop_size, width)
    crop_h = min(crop_size, height)
    x1, y1, x2, y2 = box
    center_x = (x1 + x2) / 2
    center_y = (y1 + y2) / 2
    left = int(round(center_x - crop_w / 2))
    top = int(round(center_y - crop_h / 2))
    left = max(0, min(width - crop_w, left))
    top = max(0, min(height - crop_h, top))
    return [left, top, left + crop_w, top + crop_h]


def _pad_to_size(img: Image.Image, crop_size: int) -> Image.Image:
    mode = img.mode if img.mode in {"RGB", "RGBA", "L"} else "RGB"
    if img.mode != mode:
        img = img.convert(mode)
    fill = 0 if mode == "L" else (0, 0, 0, 0) if mode == "RGBA" else (0, 0, 0)
    canvas = Image.new(mode, (crop_size, crop_size), fill)
    canvas.paste(img, (0, 0))
    return canvas


def _output_path(args: Dict[str, Any], image_path: Path, box: List[int], crop_size: int) -> Path:
    if args.get("output") or args.get("output_path"):
        return Path(str(args.get("output") or args.get("output_path")))
    digest = hashlib.sha1(f"{image_path}:{box}:{crop_size}".encode("utf-8")).hexdigest()[:10]
    suffix = image_path.suffix if image_path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"} else ".jpg"
    return DEFAULT_OUTPUT_DIR / f"{image_path.stem}_crop_{digest}{suffix}"


def _mime_for(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in {".jpg", ".jpeg"}:
        return "image/jpeg"
    if suffix == ".png":
        return "image/png"
    if suffix == ".webp":
        return "image/webp"
    return "application/octet-stream"
