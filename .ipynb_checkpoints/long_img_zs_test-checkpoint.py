#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import re
import time
from pathlib import Path
from typing import Any, Dict, Mapping

import matplotlib.patches as patches
import matplotlib.pyplot as plt

from core import DEFAULT_MODEL_POOL, SkillRegistry, ToolExecutor
import core.sam_utils as sam_utils
import core.yolo_utils as yolo_utils
from core.router_client import RouterClient
from core.settings import (
    DEFAULT_IMAGE_BY_QUESTION,
    DEFAULT_QUESTION,
    ROUTER_API_URL,
    ROUTER_MODEL,
    SKILLS_DIR,
)
from long_zs_test import (
    build_prompt,
    extract_json_payload,
    normalize_plan,
    print_step_result,
)


YOLO_TOOLS = {"light_harbor_detector", "light_ship_airplane_detector"}
SAM3_TOOLS = {"segmenter", "open_world_semantic_detector"}
VISUAL_TOOLS = YOLO_TOOLS | SAM3_TOOLS
TOKEN_RE = re.compile(r"([^\.\[\]]+)|\[(\d+)\]")
COLORS = [
    "#e41a1c",
    "#377eb8",
    "#4daf4a",
    "#984ea3",
    "#ff7f00",
    "#a65628",
    "#f781bf",
    "#999999",
]


def disable_tool_image_saves() -> None:
    def skip_yolo_save(*_args: Any, **_kwargs: Any) -> None:
        return None

    def skip_sam_save(*_args: Any, **kwargs: Any) -> Dict[str, Any]:
        return {
            "kind": "image",
            "role": kwargs.get("role", "segmentation_visualization"),
            "path": "",
            "mime": "matplotlib/display-only",
        }

    yolo_utils._save_visualization = skip_yolo_save
    sam_utils._save_visualization = skip_sam_save


def image_for_question(question: str, image_path: str | None) -> str:
    if image_path:
        return image_path
    return DEFAULT_IMAGE_BY_QUESTION.get(question.strip(), "")


def resolve_value(value: Any, context: Mapping[str, Any]) -> Any:
    if isinstance(value, str) and value.startswith("$"):
        return resolve_reference(value, context)
    if isinstance(value, list):
        return [resolve_value(item, context) for item in value]
    if isinstance(value, dict):
        return {key: resolve_value(item, context) for key, item in value.items()}
    return value


def resolve_reference(reference: str, context: Mapping[str, Any]) -> Any:
    if reference == "$input":
        return context["input"]
    if reference == "$text_context":
        return context.get("text_context", "")

    path = reference[1:]
    first, _, rest = path.partition(".")
    current: Any = context["results"][first]
    if not rest:
        return current
    for token in path_tokens(rest):
        current = current[token]
    return current


def path_tokens(path: str) -> list[str | int]:
    tokens: list[str | int] = []
    for part in path.split("."):
        for match in TOKEN_RE.finditer(part):
            name, index = match.groups()
            tokens.append(int(index) if index is not None else name)
    return tokens


def visual_items(plan: Mapping[str, Any], context: Mapping[str, Any]) -> list[Dict[str, Any]]:
    items: list[Dict[str, Any]] = []
    for index, (tool, raw_args) in enumerate(plan.get("c", []), start=1):
        if tool not in VISUAL_TOOLS:
            continue
        result = context["results"].get(tool)
        if not result or not result.get("ok"):
            continue

        args = resolve_value(raw_args, context)
        image = args.get("image") or args.get("image_path") or context["input"]
        data = result.get("data") or {}
        records = data.get("detections") if tool in YOLO_TOOLS else data.get("segments")
        items.append(
            {
                "index": index,
                "tool": tool,
                "kind": "YOLO" if tool in YOLO_TOOLS else "SAM3",
                "image": str(image),
                "records": records or [],
            }
        )
    return items


def show_visualizations(items: list[Dict[str, Any]]) -> None:
    if not items:
        print("\n=== VISUALIZATION ===")
        print("没有可视化项：本次执行未成功产出 YOLO detections 或 SAM3 segments。")
        return

    cols = min(2, len(items))
    rows = math.ceil(len(items) / cols)
    fig, axes = plt.subplots(rows, cols, figsize=(8 * cols, 6 * rows), squeeze=False)
    for ax in axes.ravel():
        ax.axis("off")

    for ax, item in zip(axes.ravel(), items):
        image_path = Path(item["image"])
        if not image_path.exists():
            ax.set_title(f"STEP {item['index']} {item['tool']}\nimage not found: {image_path}")
            continue

        ax.imshow(plt.imread(str(image_path)))
        ax.set_title(f"STEP {item['index']} {item['tool']} ({item['kind']})  count={len(item['records'])}")
        ax.axis("off")
        draw_records(ax, item["records"])

    fig.tight_layout()
    plt.show()


def draw_records(ax: Any, records: list[Mapping[str, Any]]) -> None:
    for index, record in enumerate(records, start=1):
        box = record.get("box")
        if not box or len(box) != 4:
            continue
        x1, y1, x2, y2 = [float(value) for value in box]
        color = COLORS[(index - 1) % len(COLORS)]
        rect = patches.Rectangle(
            (x1, y1),
            x2 - x1,
            y2 - y1,
            linewidth=2,
            edgecolor=color,
            facecolor="none",
        )
        ax.add_patch(rect)

        label = str(record.get("class", "target"))
        if record.get("confidence") is not None:
            label = f"{label} {float(record['confidence']):.2f}"
        ax.text(
            x1,
            max(0, y1 - 4),
            label,
            color="white",
            fontsize=9,
            bbox={"facecolor": color, "alpha": 0.85, "pad": 2, "edgecolor": "none"},
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="router -> skaw tools long flow test with matplotlib visualization")
    parser.add_argument("--question", default=DEFAULT_QUESTION)
    parser.add_argument("--image", default=None)
    parser.add_argument("--error-injection", action="store_true")
    args = parser.parse_args()

    start = time.perf_counter()
    registry = SkillRegistry(SKILLS_DIR)
    question = args.question
    image_path = image_for_question(question, args.image)
    if not image_path:
        raise ValueError("missing input image; pass --image")

    prompt = build_prompt(registry, question, image_path, error_injection=args.error_injection)
    print(f"正在请求 router：{ROUTER_API_URL}")
    print(f"question={question}")
    print(f"image={image_path}\n")

    router = RouterClient(api_url=ROUTER_API_URL, model=ROUTER_MODEL)
    raw_text = router.chat_text(prompt, max_tokens=4096, temperature=0.2)
    print("=== ROUTER RAW OUTPUT ===")
    print(raw_text)
    print("=== END ROUTER RAW OUTPUT ===\n")

    payload = extract_json_payload(raw_text)
    plan = normalize_plan(payload)

    print("=== NORMALIZED PLAN ===")
    print(json.dumps(plan, ensure_ascii=False, indent=2))

    disable_tool_image_saves()
    executor = ToolExecutor(models=DEFAULT_MODEL_POOL)
    context = executor.execute(plan, input_image=image_path)

    print("\n=== TOOL RESULTS ===")
    for index, (tool, _args) in enumerate(plan["c"], start=1):
        result = context["results"].get(tool)
        if result is None:
            print(f"\n--- STEP {index}: {tool} ---")
            print("not executed")
            continue
        print_step_result(index, tool, result)
        if not result.get("ok"):
            print("流程在该步骤失败，后续步骤未执行。")
            break

    print("\n=== SUMMARY ===")
    summary = []
    for tool, result in context["results"].items():
        summary.append(
            {
                "tool": tool,
                "ok": result.get("ok"),
                "type": result.get("type"),
                "error": result.get("error"),
                "artifact_count": len(result.get("artifacts") or []),
            }
        )
    print(json.dumps(summary, ensure_ascii=False, indent=2))

    final = context["results"].get("intelligence_generation")
    if final and final.get("text"):
        print("\n=== FINAL INTELLIGENCE ===")
        print(final["text"])

    show_visualizations(visual_items(plan, context))

    elapsed = time.perf_counter() - start
    print(f"\n总耗时：{elapsed:.3f} 秒")
    return 0 if all(item["ok"] for item in summary) else 1


if __name__ == "__main__":
    raise SystemExit(main())
