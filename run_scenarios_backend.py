#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any, Dict, Iterable, Mapping

from core import DEFAULT_MODEL_POOL, ToolExecutor
from core.settings import DEFAULT_IMAGE_BY_QUESTION
from long_zs_test import print_step_result

LONG_QUESTION = "侦察西南角港口附近船只动向"
SHORT_QUESTION = "汇报该区域情况"

LONG_IMAGE = DEFAULT_IMAGE_BY_QUESTION[LONG_QUESTION]
SHORT_IMAGE = DEFAULT_IMAGE_BY_QUESTION[SHORT_QUESTION]

OUTPUT_DIR = Path("outputs/scenario_runs")

VISUAL_TOOLS = {
    "light_harbor_detector",
    "open_world_semantic_detector",
    "ship_detector",
    "detection_evaluation",
    "light_image_understanding",
    "ship_motion_state",
    "image_cropper",
    "light_ship_airplane_detector",
    "segmenter",
}

SCENARIOS: Dict[str, Dict[str, Any]] = {
    "long": {
        "question": LONG_QUESTION,
        "image": LONG_IMAGE,
        "plan": {
            "c": [
                ["image_info_analyzer", {"image": "$input"}],
                ["light_image_understanding", {"image": "$input"}],
                ["light_harbor_detector", {"image": "$input"}],
                ["image_cropper", {"image": "$input", "box": "$image_info_analyzer.data.regions.southwest"}],
                ["ship_detector", {"image": "$image_cropper.artifacts[0].path"}],
                ["detection_evaluation", {"image": "$image_cropper.artifacts[0].path"}],
                ["ship_motion_state", {"image": "$image_cropper.artifacts[0].path"}],
                [
                    "intelligence_generation",
                    {
                        "image": "$image_cropper.artifacts[0].path",
                        "inputs": "$text_context",
                        "prompt": LONG_QUESTION,
                        "format": "中文情报结论",
                    },
                ],
            ]
        },
    },
    "short": {
        "question": SHORT_QUESTION,
        "image": SHORT_IMAGE,
        "plan": {
            "c": [
                ["image_info_analyzer", {"image": "$input"}],
                ["segmenter", {"image": "$input"}],
                [
                    "intelligence_generation",
                    {
                        "image": "$input",
                        "inputs": "$text_context",
                        "prompt": SHORT_QUESTION,
                        "format": "中文情报结论",
                    },
                ],
            ]
        },
    },
}


def artifact_paths(result: Mapping[str, Any]) -> list[str]:
    paths: list[str] = []
    for artifact in result.get("artifacts") or []:
        path = artifact.get("path")
        if path:
            paths.append(str(path))
    return paths


def summarize_result(tool: str, result: Mapping[str, Any]) -> Dict[str, Any]:
    data = result.get("data") or {}
    return {
        "tool": tool,
        "ok": bool(result.get("ok")),
        "type": result.get("type"),
        "error": result.get("error"),
        "text": result.get("text", ""),
        "artifact_paths": artifact_paths(result),
        "artifact_paths_exist": [Path(path).exists() for path in artifact_paths(result)],
        "detections": len(data.get("detections") or []),
        "segments": len(data.get("segments") or []),
        "ships": len(data.get("ships") or []),
        "wakes": len(data.get("wakes") or []),
    }


def validate_visual_outputs(plan: Mapping[str, Any], context: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    for tool, _args in plan.get("c", []):
        if tool not in VISUAL_TOOLS:
            continue
        result = (context.get("results") or {}).get(tool)
        if not result or not result.get("ok"):
            continue
        paths = artifact_paths(result)
        if not paths:
            errors.append(f"{tool} succeeded but returned no visualization artifact")
            continue
        missing = [path for path in paths if not Path(path).exists()]
        if missing:
            errors.append(f"{tool} visualization artifact missing: {missing}")
    return errors


def run_scenario(name: str, *, stop_on_error: bool = True) -> Dict[str, Any]:
    spec = SCENARIOS[name]
    question = spec["question"]
    image = spec["image"]
    plan = spec["plan"]

    if not Path(image).exists():
        raise FileNotFoundError(f"scenario image not found: {image}")

    print(f"\n===== SCENARIO: {name} =====")
    print(f"question={question}")
    print(f"image={image}")
    print("plan=")
    print(json.dumps(plan, ensure_ascii=False, indent=2))

    start = time.perf_counter()
    executor = ToolExecutor(models=DEFAULT_MODEL_POOL)
    context: Dict[str, Any] = {"input": image, "results": {}, "text_context": ""}
    step_summaries: list[Dict[str, Any]] = []

    for event in executor.execute_iter(plan, input_image=image):
        context = event["context"]
        index = int(event["index"])
        tool = str(event["tool"])
        result = event["result"]
        print_step_result(index, tool, result)

        summary = summarize_result(tool, result)
        step_summaries.append(summary)
        if not result.get("ok"):
            print(f"\nERROR: {tool} failed: {result.get('error')}")
            if stop_on_error:
                break

    visual_errors = validate_visual_outputs(plan, context)
    final = (context.get("results") or {}).get("intelligence_generation") or {}
    elapsed = time.perf_counter() - start

    run_record = {
        "scenario": name,
        "question": question,
        "image": image,
        "plan": plan,
        "summary": step_summaries,
        "visual_errors": visual_errors,
        "final_text": final.get("text", ""),
        "elapsed_seconds": round(elapsed, 3),
        "ok": all(item["ok"] for item in step_summaries)
        and not visual_errors
        and bool(final.get("text")),
    }

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_path = OUTPUT_DIR / f"{name}_last.json"
    output_path.write_text(json.dumps(run_record, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n=== SUMMARY ===")
    print(json.dumps(step_summaries, ensure_ascii=False, indent=2))
    if visual_errors:
        print("\n=== VISUALIZATION ERRORS ===")
        print(json.dumps(visual_errors, ensure_ascii=False, indent=2))
    if final.get("text"):
        print("\n=== FINAL RESULT ===")
        print(final["text"])
    print(f"\noutput={output_path}")
    print(f"elapsed={elapsed:.3f}s")
    print(f"ok={run_record['ok']}")
    return run_record


def scenario_names(raw: str) -> Iterable[str]:
    if raw == "all":
        return ("long", "short")
    return (raw,)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run fixed SKAW backend scenarios with tool execution.")
    parser.add_argument("--scenario", choices=["long", "short", "all"], default="all")
    parser.add_argument("--keep-going", action="store_true", help="continue after a failed tool")
    args = parser.parse_args()

    records = [run_scenario(name, stop_on_error=not args.keep_going) for name in scenario_names(args.scenario)]
    return 0 if all(record["ok"] for record in records) else 1


if __name__ == "__main__":
    raise SystemExit(main())
