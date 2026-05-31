from __future__ import annotations

from typing import Any, Dict

from core.model_pool import DEFAULT_MODEL_POOL
from core.sam_utils import run_sam3_text_segmentation
from core.tool_protocol import error_result, success_result

TOOL_NAME = "correlation_analysis"
PROMPTS = ["ship in sea"]
SAM3_CONF = 0.24


def run(args: Dict[str, Any], context: Dict[str, Any] | None = None, models: Any = None) -> Dict[str, Any]:
    image = args.get("image") or args.get("image_path")
    if not image and context:
        image = context.get("input")
    if not image:
        return error_result(tool=TOOL_NAME, error="missing required argument: image", result_type="segmentation")
    pool = models or DEFAULT_MODEL_POOL
    predictor = pool.sam3_predictor
    old_conf = _set_predictor_conf(predictor, SAM3_CONF)
    try:
        segments, artifact = run_sam3_text_segmentation(
            predictor=predictor,
            image=str(image),
            prompts=PROMPTS,
            tool_name=TOOL_NAME,
            include_segments=True,
        )
    except Exception as exc:
        return error_result(tool=TOOL_NAME, error=str(exc), result_type="segmentation")
    finally:
        _restore_predictor_conf(old_conf)

    data = {"prompts": PROMPTS, "conf": SAM3_CONF, "display_only": False, "segments": segments}
    return success_result(
        tool=TOOL_NAME,
        result_type="segmentation",
        data=data,
        artifacts=[artifact],
        text=f"以阈值{SAM3_CONF}完成ship in sea语义分割与关联展示，得到{len(segments)}个候选区域。",
    )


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
