#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping

from core import DEFAULT_MODEL_POOL, SkillRegistry, ToolExecutor
from core.router_client import RouterClient
from core.settings import (
    DEFAULT_IMAGE_BY_QUESTION,
    DEFAULT_QUESTION,
    FIXED_SCENE_QUESTIONS,
    ROUTER_API_URL,
    ROUTER_MODEL,
    SCENE_SKILL_PATH,
    SKILLS_DIR,
)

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


def scene_context_for(question: str) -> str:
    path = Path(SCENE_SKILL_PATH)
    if question.strip() in FIXED_SCENE_QUESTIONS and path.exists():
        return path.read_text(encoding="utf-8").strip()
    return ""


def image_for_question(question: str, image_path: str | None) -> str:
    if image_path:
        return image_path
    return DEFAULT_IMAGE_BY_QUESTION.get(question.strip(), "")


def build_prompt(registry: SkillRegistry, question: str, image_path: str, error_injection: bool = False) -> str:
    scene_context = scene_context_for(question)
    runtime_sections = [f"用户任务：{question}"]
    if image_path:
        runtime_sections.append(f"输入图像：{image_path}")
    if error_injection:
        runtime_sections.append("运行时事件：错误注入已触发，突发程序调用，显存不足。请在思考中说明风险，并调整工具规划。")

    # 这段只约束 JSON 可执行参数，不改变 scene.md 指定的工具顺序。
    runtime_sections.append(
        "执行参数约定：最终 JSON 必须使用 {\"c\": [[工具名, 参数对象], ...]}。"
        "图像参数统一使用 image；原图写 $input；裁剪图写 $image_cropper.artifacts[0].path；"
        "西南角裁剪框写 $image_info_analyzer.data.regions.southwest；"
        "情报生成工具 inputs 写 $text_context。"
    )

    if scene_context:
        sections = [scene_context, *runtime_sections]
    else:
        sections = [registry.system_prompt(), "可用工具语义描述：", registry.semantic_context(), *runtime_sections]
    return "\n\n".join(section for section in sections if section).strip()


def extract_json_payload(text: str) -> Dict[str, Any]:
    candidates = []
    fenced = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.S)
    candidates.extend(fenced)
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        candidates.append(text[start : end + 1])

    last_error: Exception | None = None
    for candidate in candidates:
        try:
            payload = json.loads(candidate)
            if isinstance(payload, dict):
                return payload
        except json.JSONDecodeError as exc:
            last_error = exc
    raise ValueError(f"router output does not contain a valid JSON object: {last_error}")


def normalize_plan(payload: Mapping[str, Any]) -> Dict[str, Any]:
    if isinstance(payload.get("c"), list):
        calls = payload["c"]
    elif isinstance(payload.get("steps"), list):
        calls = []
        for step in payload["steps"]:
            if not isinstance(step, dict):
                continue
            tool = step.get("tool") or step.get("name") or step.get("工具")
            args = step.get("input") or step.get("args") or step.get("参数") or {}
            if tool:
                calls.append([tool, args])
    elif isinstance(payload.get("tool_sequence"), list):
        calls = [[tool, {}] for tool in payload["tool_sequence"]]
    else:
        raise ValueError('router JSON must contain field "c", "steps", or "tool_sequence"')

    normalized = []
    for call in calls:
        if not isinstance(call, list) or len(call) != 2:
            raise ValueError(f"invalid call item: {call!r}")
        raw_tool, raw_args = call
        if not isinstance(raw_tool, str):
            raise ValueError(f"invalid tool name: {raw_tool!r}")
        tool = TOOL_ALIASES.get(raw_tool, raw_tool)
        args = dict(raw_args) if isinstance(raw_args, dict) else {}
        normalized.append([tool, normalize_args(tool, args)])
    return {"c": normalized}


def normalize_args(tool: str, args: Dict[str, Any]) -> Dict[str, Any]:
    args = {"image" if key == "image_path" else key: value for key, value in args.items()}

    if tool == "image_info_analyzer":
        args.setdefault("image", "$input")

    elif tool == "light_image_understanding":
        args.setdefault("image", "$image_cropper.artifacts[0].path")

    elif tool == "light_harbor_detector":
        args.setdefault("image", "$image_cropper.artifacts[0].path")
        args.setdefault("threshold", 0.1)

    elif tool == "image_cropper":
        args.setdefault("image", "$input")
        args.setdefault("box", "$image_info_analyzer.data.regions.southwest")
        args.pop("crop_region", None)
        args.pop("region", None)
        args.pop("reference", None)

    elif tool == "light_ship_airplane_detector":
        args.setdefault("image", "$image_cropper.artifacts[0].path")
        args.setdefault("threshold", 0.1)
        if "target_class" in args and "classes" not in args:
            args["classes"] = [args.pop("target_class")]

    elif tool == "ship_detector":
        args.setdefault("image", "$image_cropper.artifacts[0].path")

    elif tool == "ship_motion_state":
        args.setdefault("image", "$image_cropper.artifacts[0].path")
        if "detection_boxes" in args and "ship_detections" not in args:
            value = args.pop("detection_boxes")
            if isinstance(value, str):
                args["ship_detections"] = "$ship_detector.data.ships"
            else:
                args["ship_detections"] = value

    elif tool == "detection_evaluation":
        args.setdefault("image", "$image_cropper.artifacts[0].path")
        args.pop("inputs", None)
        args.pop("task", None)

    elif tool == "segmenter":
        args.setdefault("image", "$image_cropper.artifacts[0].path")

    elif tool == "open_world_semantic_detector":
        args.setdefault("image", "$image_cropper.artifacts[0].path")
        if "text_prompt" in args and "prompts" not in args:
            args["prompts"] = [args.pop("text_prompt")]
        elif "prompt" in args and "prompts" not in args:
            args["prompts"] = [args.pop("prompt")]
        args.setdefault("prompts", ["harbor", "ship", "sea", "ship wake"])

    elif tool == "image_understanding":
        args.setdefault("image", "$image_cropper.artifacts[0].path")
        args.setdefault("prompt", "请结合局部图，描述西南角港口附近是否存在船只、尾迹或疑似运动线索。")

    elif tool == "intelligence_generation":
        args.setdefault("image", "$image_cropper.artifacts[0].path")
        if "analysis_results" in args and "inputs" not in args:
            args["inputs"] = args.pop("analysis_results")
        if "output_format" in args and "format" not in args:
            args["format"] = args.pop("output_format")
        args["inputs"] = "$text_context"
        args.setdefault("format", "中文情报结论、可信度及限制条件")

    return args


def print_step_result(index: int, tool: str, result: Mapping[str, Any]) -> None:
    print(f"\n--- STEP {index}: {tool} ---")
    print(f"ok={result.get('ok')} type={result.get('type')} error={result.get('error')}")
    if result.get("text"):
        text = str(result["text"])
        print("text:")
        print(text[:1200] + ("..." if len(text) > 1200 else ""))
    data = result.get("data") or {}
    if data:
        keys = sorted(data.keys())
        print(f"data_keys={keys}")
        if "detections" in data:
            print(f"detections_count={len(data.get('detections') or [])}")
            print(json.dumps((data.get("detections") or [])[:3], ensure_ascii=False, indent=2))
        if "segments" in data:
            print(f"segments_count={len(data.get('segments') or [])}")
        if "wakes" in data:
            print(f"wakes_count={len(data.get('wakes') or [])}")
    artifacts = result.get("artifacts") or []
    if artifacts:
        print("artifacts:")
        print(json.dumps(artifacts, ensure_ascii=False, indent=2))


def main() -> int:
    parser = argparse.ArgumentParser(description="router -> skaw tools long flow test")
    parser.add_argument("--question", default=DEFAULT_QUESTION)
    parser.add_argument("--image", default=None)
    parser.add_argument("--error-injection", action="store_true")
    parser.add_argument("--save-router-output", default="outputs/router_last.json")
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
    output_path = Path(args.save_router_output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps({"raw_text": raw_text, "payload": payload, "normalized_plan": plan}, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== NORMALIZED PLAN ===")
    print(json.dumps(plan, ensure_ascii=False, indent=2))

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

    elapsed = time.perf_counter() - start
    print(f"\n总耗时：{elapsed:.3f} 秒")
    return 0 if all(item["ok"] for item in summary) else 1


if __name__ == "__main__":
    raise SystemExit(main())
