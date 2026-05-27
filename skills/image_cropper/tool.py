from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Dict, Iterable, List

from PIL import Image

from core.tool_protocol import error_result, success_result

TOOL_NAME = "image_cropper"
DEFAULT_OUTPUT_DIR = Path("outputs/crops")


def run(args: Dict[str, Any], context: Dict[str, Any] | None = None, models: Any = None) -> Dict[str, Any]:
    image = args.get("image") or args.get("image_path")
    raw_box = args.get("box") or args.get("crop_box")
    if not image:
        return error_result(tool=TOOL_NAME, error="missing required argument: image")
    if raw_box is None:
        return error_result(tool=TOOL_NAME, error="missing required argument: box")

    image_path = Path(str(image))
    if not image_path.exists():
        return error_result(tool=TOOL_NAME, error=f"image not found: {image_path}")

    try:
        with Image.open(image_path) as img:
            box = _normalize_box(raw_box, img.width, img.height)
            cropped = img.crop(tuple(box))
            output_path = _output_path(args, image_path, box)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            save_kwargs: Dict[str, Any] = {}
            if output_path.suffix.lower() in {".jpg", ".jpeg"} and cropped.mode not in {"RGB", "L"}:
                cropped = cropped.convert("RGB")
            if output_path.suffix.lower() in {".jpg", ".jpeg"}:
                save_kwargs["quality"] = 95
            cropped.save(output_path, **save_kwargs)
            data = {
                "source_image": str(image_path),
                "crop_box": box,
                "width": cropped.width,
                "height": cropped.height,
            }
    except Exception as exc:
        return error_result(tool=TOOL_NAME, error=str(exc))

    artifact = {
        "kind": "image",
        "role": "crop",
        "path": str(output_path),
        "mime": _mime_for(output_path),
    }
    text = f"已裁剪图像区域{box}，输出局部图{output_path}。"
    return success_result(tool=TOOL_NAME, result_type="image", data=data, artifacts=[artifact], text=text)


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


def _output_path(args: Dict[str, Any], image_path: Path, box: List[int]) -> Path:
    if args.get("output") or args.get("output_path"):
        return Path(str(args.get("output") or args.get("output_path")))
    digest = hashlib.sha1(f"{image_path}:{box}".encode("utf-8")).hexdigest()[:10]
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
