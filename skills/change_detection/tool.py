from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Sequence

import cv2
import numpy as np

from core.model_pool import DEFAULT_MODEL_POOL
from core.tool_protocol import error_result, success_result

TOOL_NAME = "change_detection"
DEFAULT_OUTPUT_DIR = Path("outputs/vis")
_PREDICTORS: dict[tuple[float, bool], Any] = {}


def run(args: Dict[str, Any], context: Dict[str, Any] | None = None, models: Any = None) -> Dict[str, Any]:
    before = args.get("before") or args.get("before_image")
    after = args.get("after") or args.get("after_image")
    prompts = args.get("prompts") or args.get("text_prompts") or []
    conf = float(args.get("conf", 0.15))
    if isinstance(prompts, str):
        prompts = [prompts]
    if not before or not after:
        return error_result(tool=TOOL_NAME, error="missing required arguments: before, after", result_type="change_detection")
    if not prompts:
        return error_result(tool=TOOL_NAME, error="prompts must not be empty", result_type="change_detection")

    before_path = Path(str(before))
    after_path = Path(str(after))
    if not before_path.exists():
        return error_result(tool=TOOL_NAME, error=f"image not found: {before_path}", result_type="change_detection")
    if not after_path.exists():
        return error_result(tool=TOOL_NAME, error=f"image not found: {after_path}", result_type="change_detection")

    try:
        predictor = _predictor(conf=conf, models=models)
        before_rgb, before_mask = _segment_image(predictor, before_path, prompts)
        after_rgb, after_mask = _segment_image(predictor, after_path, prompts)
        if before_mask.shape != after_mask.shape:
            before_mask = cv2.resize(
                before_mask.astype(np.uint8),
                (after_mask.shape[1], after_mask.shape[0]),
                interpolation=cv2.INTER_NEAREST,
            ).astype(bool)

        diff_mask = np.logical_and(after_mask, np.logical_not(before_mask))
        out_dir = Path(args.get("output_dir") or DEFAULT_OUTPUT_DIR)
        out_dir.mkdir(parents=True, exist_ok=True)
        stem = f"{before_path.stem}_{after_path.stem}"
        before_vis = out_dir / f"{TOOL_NAME}_{before_path.stem}_mask.jpg"
        after_vis = out_dir / f"{TOOL_NAME}_{after_path.stem}_mask.jpg"
        diff_vis = out_dir / f"{TOOL_NAME}_{stem}_diff.jpg"

        _write_overlay(before_rgb, before_mask, before_vis, color=(0, 190, 255), alpha=0.48)
        _write_overlay(after_rgb, after_mask, after_vis, color=(0, 190, 255), alpha=0.48)
        _write_overlay(after_rgb, diff_mask, diff_vis, color=(255, 0, 0), alpha=0.55)

        before_area = int(before_mask.sum())
        after_area = int(after_mask.sum())
        diff_area = int(diff_mask.sum())
    except Exception as exc:
        return error_result(tool=TOOL_NAME, error=str(exc), result_type="change_detection")

    artifacts = [
        {"kind": "image", "role": "before_segmentation", "path": str(before_vis), "mime": "image/jpeg"},
        {"kind": "image", "role": "after_segmentation", "path": str(after_vis), "mime": "image/jpeg"},
        {"kind": "image", "role": "change_detection", "path": str(diff_vis), "mime": "image/jpeg"},
    ]
    data = {
        "before": str(before_path),
        "after": str(after_path),
        "prompts": list(prompts),
        "conf": conf,
        "before_mask_pixels": before_area,
        "after_mask_pixels": after_area,
        "change_mask_pixels": diff_area,
        "changed": diff_area > 0,
    }
    text = (
        f"变化检测完成。提示词{list(prompts)}，前时相掩码面积{before_area}像素，"
        f"后时相掩码面积{after_area}像素，新增变化面积{diff_area}像素。"
    )
    return success_result(tool=TOOL_NAME, result_type="change_detection", data=data, artifacts=artifacts, text=text)


def _predictor(*, conf: float, models: Any = None) -> Any:
    pool = models or DEFAULT_MODEL_POOL
    import torch
    from ultralytics.models.sam import SAM3SemanticPredictor

    half = torch.cuda.is_available()
    key = (round(conf, 4), half)
    if key not in _PREDICTORS:
        model_path = pool.sam3_model_path if hasattr(pool, "sam3_model_path") else DEFAULT_MODEL_POOL.sam3_model_path
        overrides = {
            "conf": conf,
            "task": "segment",
            "mode": "predict",
            "model": str(model_path),
            "half": half,
            "save": False,
            "verbose": False,
        }
        _PREDICTORS[key] = SAM3SemanticPredictor(overrides=overrides)
    return _PREDICTORS[key]


def _segment_image(predictor: Any, image_path: Path, prompts: Sequence[str]) -> tuple[np.ndarray, np.ndarray]:
    image_bgr = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if image_bgr is None:
        raise FileNotFoundError(f"failed to read image: {image_path}")
    image_rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
    predictor.set_image(str(image_path))
    results = predictor(text=list(prompts))
    if not results:
        return image_rgb, np.zeros(image_rgb.shape[:2], dtype=bool)
    result = results[0]
    masks = getattr(result, "masks", None)
    if masks is None or getattr(masks, "data", None) is None:
        return image_rgb, np.zeros(image_rgb.shape[:2], dtype=bool)
    masks_data = masks.data.cpu().numpy()
    if masks_data.size == 0:
        return image_rgb, np.zeros(image_rgb.shape[:2], dtype=bool)
    combined = np.any(masks_data, axis=0)
    if combined.shape != image_rgb.shape[:2]:
        combined = cv2.resize(
            combined.astype(np.uint8),
            (image_rgb.shape[1], image_rgb.shape[0]),
            interpolation=cv2.INTER_NEAREST,
        ).astype(bool)
    return image_rgb, combined


def _write_overlay(image_rgb: np.ndarray, mask: np.ndarray, output_path: Path, *, color: tuple[int, int, int], alpha: float) -> None:
    overlay = image_rgb.copy()
    color_arr = np.array(color, dtype=np.float32)
    base = overlay.astype(np.float32)
    base[mask] = base[mask] * (1.0 - alpha) + color_arr * alpha
    out_bgr = cv2.cvtColor(np.clip(base, 0, 255).astype(np.uint8), cv2.COLOR_RGB2BGR)
    cv2.imwrite(str(output_path), out_bgr)
