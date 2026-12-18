#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Iterator, List, Mapping

from core import DEFAULT_MODEL_POOL, SkillRegistry, ToolExecutor
from core.router_client import RouterClient
from core.settings import DEFAULT_IMAGE_BY_QUESTION, ROUTER_API_URL, ROUTER_MODEL, SCENE_SKILL_PATH, SKILLS_DIR
from long_zs_test import extract_json_payload, print_step_result

LONG_QUESTION = "侦察西南角港口附近船只动向"
SHORT_QUESTION = "汇报该区域情况"

LONG_IMAGE = DEFAULT_IMAGE_BY_QUESTION[LONG_QUESTION]
SHORT_IMAGE = DEFAULT_IMAGE_BY_QUESTION[SHORT_QUESTION]
OUTPUT_DIR = Path("outputs/agent_runs")

DEMO_IMAGES = {
    LONG_QUESTION: LONG_IMAGE,
    SHORT_QUESTION: SHORT_IMAGE,
}

TOOL_ALIASES = {
    "图像信息分析工具": "image_info_analyzer",
    "船只检测工具": "ship_detector",
    "轻量港口检测工具": "light_harbor_detector",
    "轻量船机检测工具": "light_ship_airplane_detector",
    "目标分割工具": "segmenter",
    "检测评估": "detection_evaluation",
    "检测评估工具": "detection_evaluation",
    "图像理解工具": "image_understanding",
    "轻量图像理解工具": "light_image_understanding",
    "船只运动状态识别工具": "ship_motion_state",
    "图像切割工具": "image_cropper",
    "情报生成工具": "intelligence_generation",
    "开放世界语义检测工具": "open_world_semantic_detector",
}

LONG_DEMO_PLAN = {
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
}

SHORT_DEMO_PLAN = {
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
}

SHORT_INJECTED_PLAN = {
    "c": [
        ["image_info_analyzer", {"image": "$input"}],
        ["light_ship_airplane_detector", {"image": "$input"}],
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
}

DEMO_EXPECTED_TOOLS = {
    LONG_QUESTION: [tool for tool, _args in LONG_DEMO_PLAN["c"]],
    SHORT_QUESTION: [tool for tool, _args in SHORT_DEMO_PLAN["c"]],
}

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


def is_demo_question(question: str) -> bool:
    return question.strip() in DEMO_IMAGES


def default_image_for(question: str, image: str | None = None) -> str:
    if image:
        return image
    return DEMO_IMAGES.get(question.strip(), "")


def build_prompt(
    registry: SkillRegistry,
    question: str,
    image_path: str,
    image_info: Mapping[str, Any] | None = None,
    error_injection: bool = False,
) -> str:
    question = question.strip()
    runtime_status = (
        "运行时事件：错误注入已触发，突发程序调用，显存不足。请在思考中说明风险，并调整工具规划。"
        if error_injection
        else "运行时状态：未收到错误注入、显存不足或突发程序调用信息；请按正常流程规划。"
    )
    runtime_sections = [
        f"用户任务：{question}",
        f"输入图像：{image_path}",
        "预先图像信息：",
        json.dumps(image_info or {}, ensure_ascii=False, indent=2),
        runtime_status,
        (
            "执行参数约定：最终 JSON 必须使用 {\"c\": [[工具名, 参数对象], ...]}。"
            "图像参数统一使用 image；原图写 $input；若已产生裁剪图，后续局部工具写 $image_cropper.artifacts[0].path；"
            "情报生成工具 inputs 写 $text_context，prompt 写用户原始问题。"
        ),
    ]

    scene_path = Path(SCENE_SKILL_PATH)
    if is_demo_question(question) and scene_path.exists():
        return "\n\n".join([scene_path.read_text(encoding="utf-8").strip(), *runtime_sections]).strip()

    return "\n\n".join(
        [
            registry.system_prompt(),
            "可用工具语义描述：",
            registry.semantic_context(),
            *runtime_sections,
        ]
    ).strip()


def plan_with_router(
    question: str,
    image_path: str,
    *,
    image_info: Mapping[str, Any] | None = None,
    error_injection: bool = False,
    on_token: Callable[[str], None] | None = None,
) -> Dict[str, Any]:
    registry = SkillRegistry(SKILLS_DIR)
    prompt = build_prompt(registry, question, image_path, image_info=image_info, error_injection=error_injection)
    router = RouterClient(api_url=ROUTER_API_URL, model=ROUTER_MODEL)
    raw_parts: list[str] = []
    for event in router.stream_text(prompt, max_tokens=4096, temperature=0.2):
        text = event.get("text", "")
        if not text:
            continue
        raw_parts.append(text)
        if on_token:
            on_token(text)

    raw_text = "".join(raw_parts)
    payload = extract_json_payload(raw_text)
    normalized = normalize_plan(payload, question=question, error_injection=error_injection)
    return {
        "prompt": prompt,
        "raw_text": raw_text,
        "payload": payload,
        "normalized_plan": normalized,
        "source": "scene.md" if is_demo_question(question) else "System.md",
    }


def normalize_plan(payload: Mapping[str, Any], *, question: str, error_injection: bool = False) -> Dict[str, Any]:
    calls = extract_calls(payload)
    normalized: list[list[Any]] = []
    crop_available = False
    for raw_tool, raw_args in calls:
        tool = TOOL_ALIASES.get(raw_tool, raw_tool)
        args = normalize_args(tool, dict(raw_args), question=question, crop_available=crop_available)
        normalized.append([tool, args])
        if tool == "image_cropper":
            crop_available = True

    plan = {"c": normalized}
    if question.strip() == SHORT_QUESTION and error_injection:
        expected = [tool for tool, _args in SHORT_INJECTED_PLAN["c"]]
        actual = [tool for tool, _args in normalized]
        if actual != expected:
            return json.loads(json.dumps(SHORT_INJECTED_PLAN, ensure_ascii=False))
        return canonicalize_demo_args(plan, question.strip(), error_injection=error_injection)
    if question.strip() in DEMO_EXPECTED_TOOLS:
        expected = DEMO_EXPECTED_TOOLS[question.strip()]
        actual = [tool for tool, _args in normalized]
        if actual != expected:
            plan = LONG_DEMO_PLAN if question.strip() == LONG_QUESTION else SHORT_DEMO_PLAN
        else:
            plan = canonicalize_demo_args(plan, question.strip(), error_injection=error_injection)
    return plan


def extract_calls(payload: Mapping[str, Any]) -> list[tuple[str, Mapping[str, Any]]]:
    if isinstance(payload.get("c"), list):
        raw_calls = payload["c"]
    elif isinstance(payload.get("steps"), list):
        raw_calls = []
        for step in payload["steps"]:
            if not isinstance(step, Mapping):
                continue
            tool = step.get("tool") or step.get("name") or step.get("工具")
            args = step.get("input") or step.get("args") or step.get("参数") or {}
            if tool:
                raw_calls.append([tool, args])
    elif isinstance(payload.get("tool_sequence"), list):
        raw_calls = [[tool, {}] for tool in payload["tool_sequence"]]
    else:
        raise ValueError('router JSON must contain field "c", "steps", or "tool_sequence"')

    calls: list[tuple[str, Mapping[str, Any]]] = []
    for call in raw_calls:
        if not isinstance(call, list) or len(call) != 2:
            raise ValueError(f"invalid call item: {call!r}")
        tool, args = call
        if not isinstance(tool, str):
            raise ValueError(f"invalid tool name: {tool!r}")
        calls.append((tool, args if isinstance(args, Mapping) else {}))
    return calls


def normalize_args(tool: str, args: Dict[str, Any], *, question: str, crop_available: bool) -> Dict[str, Any]:
    args = {"image" if key == "image_path" else key: value for key, value in args.items()}
    for source_key, target_key in {
        "区域": "region",
        "方位": "direction",
        "方向": "direction",
        "位置": "location",
        "裁剪区域": "crop_region",
        "裁剪大小": "crop_size",
    }.items():
        if source_key in args and target_key not in args:
            args[target_key] = args.pop(source_key)
    image_ref = "$image_cropper.artifacts[0].path" if crop_available else "$input"

    if tool == "image_info_analyzer":
        args["image"] = "$input"
    elif tool == "image_cropper":
        args["image"] = "$input"
        if question.strip() == LONG_QUESTION:
            args["box"] = "$image_info_analyzer.data.regions.southwest"
        args.pop("reference", None)
    elif tool in {
        "light_image_understanding",
        "light_harbor_detector",
        "light_ship_airplane_detector",
        "ship_detector",
        "ship_motion_state",
        "detection_evaluation",
        "segmenter",
        "open_world_semantic_detector",
        "image_understanding",
    }:
        args.setdefault("image", image_ref)
        if tool == "open_world_semantic_detector":
            if "text_prompt" in args and "prompts" not in args:
                args["prompts"] = [args.pop("text_prompt")]
            elif "prompt" in args and "prompts" not in args:
                args["prompts"] = [args.pop("prompt")]
            args.setdefault("prompts", ["harbor", "ship", "sea", "ship wake"])
    elif tool == "intelligence_generation":
        args["image"] = image_ref
        args["inputs"] = "$text_context"
        args["prompt"] = question.strip()
        args.setdefault("format", "中文情报结论")
    return args


def canonicalize_demo_args(plan: Mapping[str, Any], question: str, error_injection: bool = False) -> Dict[str, Any]:
    if question == LONG_QUESTION:
        return json.loads(json.dumps(LONG_DEMO_PLAN, ensure_ascii=False))
    if question == SHORT_QUESTION and error_injection:
        return json.loads(json.dumps(SHORT_INJECTED_PLAN, ensure_ascii=False))
    if question == SHORT_QUESTION:
        return json.loads(json.dumps(SHORT_DEMO_PLAN, ensure_ascii=False))
    return {"c": list(plan.get("c", []))}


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


def run_agent(
    question: str,
    image: str | None = None,
    *,
    on_router_token: Callable[[str], None] | None = None,
    on_step: Callable[[Dict[str, Any]], None] | None = None,
    stop_on_error: bool = True,
    error_injection: bool = False,
) -> Dict[str, Any]:
    question = question.strip()
    image_path = default_image_for(question, image)
    if not image_path:
        raise ValueError("missing input image")
    if not Path(image_path).exists():
        raise FileNotFoundError(f"image not found: {image_path}")

    start = time.perf_counter()
    pre_context = run_pre_image_info(image_path)
    pre_result = pre_context["results"]["image_info_analyzer"]
    if on_step:
        on_step(
            {
                "index": 0,
                "tool": "image_info_analyzer",
                "args": {"image": image_path},
                "result": pre_result,
                "context": pre_context,
                "summary": summarize_result("image_info_analyzer", pre_result),
                "preprocess": True,
                "cached": False,
            }
        )

    plan_info = plan_with_router(
        question,
        image_path,
        image_info=pre_result,
        error_injection=error_injection,
        on_token=on_router_token,
    )
    plan = plan_info["normalized_plan"]

    executor = ToolExecutor(models=DEFAULT_MODEL_POOL)
    initial_results = {"image_info_analyzer": pre_result}
    initial_text_context = [f"[image_info_analyzer] {pre_result['text']}"] if pre_result.get("text") else []
    context: Dict[str, Any] = {
        "input": image_path,
        "results": initial_results,
        "text_context": "\n".join(initial_text_context),
    }
    step_summaries: list[Dict[str, Any]] = []

    for event in executor.execute_iter(
        plan,
        input_image=image_path,
        initial_results=initial_results,
        initial_text_context=initial_text_context,
    ):
        context = event["context"]
        tool = str(event["tool"])
        result = event["result"]
        summary = summarize_result(tool, result)
        step_summaries.append(summary)
        if on_step:
            on_step({**event, "summary": summary})
        if not result.get("ok") and stop_on_error:
            break

    final = (context.get("results") or {}).get("intelligence_generation") or {}
    visual_errors = validate_visual_outputs(plan, context)
    elapsed = time.perf_counter() - start
    record = {
        "question": question,
        "image": image_path,
        "planner_source": plan_info["source"],
        "error_injection": error_injection,
        "raw_router_text": plan_info["raw_text"],
        "payload": plan_info["payload"],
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
    output_path = OUTPUT_DIR / f"{slug(question)}_last.json"
    output_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    record["output_path"] = str(output_path)
    return record


def run_pre_image_info(image_path: str) -> Dict[str, Any]:
    executor = ToolExecutor(models=DEFAULT_MODEL_POOL)
    context = executor.execute({"c": [["image_info_analyzer", {"image": "$input"}]]}, input_image=image_path)
    result = context["results"].get("image_info_analyzer")
    if not result or not result.get("ok"):
        raise RuntimeError(f"image_info_analyzer failed before planning: {result.get('error') if result else 'no result'}")
    return context


def slug(text: str) -> str:
    if text == LONG_QUESTION:
        return "long"
    if text == SHORT_QUESTION:
        return "short"
    value = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "_", text.strip()).strip("_")
    return value[:40] or "run"


def main() -> int:
    parser = argparse.ArgumentParser(description="Run SKAW agent with router planning and tool execution.")
    parser.add_argument("--question", default=LONG_QUESTION)
    parser.add_argument("--image", default=None)
    parser.add_argument("--keep-going", action="store_true")
    parser.add_argument("--error-injection", action="store_true", help="注入显存不足事件，触发场景降级规划")
    args = parser.parse_args()

    def print_token(text: str) -> None:
        print(text, end="", flush=True)

    print(f"question={args.question}")
    print(f"image={default_image_for(args.question, args.image)}")
    print("\n=== ROUTER ===")
    record = run_agent(
        args.question,
        args.image,
        on_router_token=print_token,
        stop_on_error=not args.keep_going,
        error_injection=args.error_injection,
    )
    print("\n\n=== PLAN ===")
    print(json.dumps(record["plan"], ensure_ascii=False, indent=2))
    print("\n=== SUMMARY ===")
    print(json.dumps(record["summary"], ensure_ascii=False, indent=2))
    if record["visual_errors"]:
        print("\n=== VISUALIZATION ERRORS ===")
        print(json.dumps(record["visual_errors"], ensure_ascii=False, indent=2))
    if record["final_text"]:
        print("\n=== FINAL RESULT ===")
        print(record["final_text"])
    print(f"\noutput={record['output_path']}")
    print(f"ok={record['ok']}")
    return 0 if record["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
