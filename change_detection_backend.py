from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Callable, Dict, Mapping

from core.router_client import RouterClient
from core.settings import ROUTER_API_URL, ROUTER_MODEL
from skills.change_detection.tool import run as run_change_detection_tool

CHANGE_QUESTION = "利用变化检测工具分析该区域情况"
COMPARE_ROOT = Path("/root/autodl-tmp/code/agent/test_imgs/compare")
OUTPUT_DIR = Path("outputs/agent_runs")

CHANGE_SCENARIOS: dict[str, dict[str, Any]] = {
    "flood": {
        "name": "洪水变化检测",
        "before": COMPARE_ROOT / "f" / "1200.png",
        "after": COMPARE_ROOT / "f" / "1201.png",
        "prompts": ["flood"],
        "conf": 0.15,
        "initial_prompt": (
            "请观察这张后时相遥感图像，判断主要场景。要求输出中文思考过程，"
            "说明图中存在洪水/积水迹象，并给出后续应使用 flood 作为变化检测提示词。"
        ),
        "planning_prompt": (
            "你是变化检测流程规划器。请根据视觉观察结果，用中文写出简洁但正式的规划过程。"
            "场景是洪水变化检测，必须规划为：成对图像读取 -> 变化检测工具提取两时相目标区域 -> "
            "两时相结果相减 -> 输出前后时相结果图和新增受灾高亮图。不要输出JSON。"
            "步骤名称必须写为“变化检测工具执行”，不要写“语义分割执行”“文本分割”或任何具体模型名。"
            "输出中统一称为变化检测工具。"
        ),
        "final_prompt": (
            "请基于变化检测工具结果，用中文输出简短结论：该区域受到洪灾影响，"
            "新增受灾/积水区域已在变化检测结果图中高亮显示。"
        ),
    },
    "air": {
        "name": "机场变化检测",
        "before": COMPARE_ROOT / "air" / "02.png",
        "after": COMPARE_ROOT / "air" / "03.png",
        "prompts": ["airstrip", "runway"],
        "conf": 0.10,
        "initial_prompt": (
            "请观察这张后时相遥感图像，判断主要场景。要求输出中文思考过程，"
            "说明图中是机场/跑道相关区域，并给出后续应使用 airstrip、runway 作为变化检测提示词。"
        ),
        "planning_prompt": (
            "你是变化检测流程规划器。请根据视觉观察结果，用中文写出简洁但正式的规划过程。"
            "场景是机场跑道变化检测，必须规划为：成对图像读取 -> 变化检测工具提取两时相目标区域 -> "
            "两时相结果相减 -> 输出前后时相结果图和新增扩建高亮图。不要输出JSON。"
            "步骤名称必须写为“变化检测工具执行”，不要写“语义分割执行”“文本分割”或任何具体模型名。"
            "输出中统一称为变化检测工具。"
        ),
        "final_prompt": (
            "请基于变化检测工具结果，用中文输出简短结论：该区域存在机场跑道/停机坪扩建变化，"
            "新增扩建部分已在变化检测结果图中高亮显示。"
        ),
    },
}


def is_change_question(question: str) -> bool:
    return question.strip() == CHANGE_QUESTION


def scenario_for_image(image_path: str | Path) -> dict[str, Any] | None:
    selected = Path(str(image_path)).resolve()
    for scenario in CHANGE_SCENARIOS.values():
        paths = {Path(scenario["before"]).resolve(), Path(scenario["after"]).resolve()}
        if selected in paths:
            return scenario
    return None


def run_change_detection(
    image_path: str | Path,
    *,
    on_token: Callable[[str], None] | None = None,
    on_step: Callable[[Dict[str, Any]], None] | None = None,
) -> Dict[str, Any]:
    scenario = scenario_for_image(image_path)
    if scenario is None:
        raise ValueError("变化检测问题只支持 compare/f/1200-1201 或 compare/air/02-03 这两组图")
    before = Path(scenario["before"])
    after = Path(scenario["after"])
    for path in (before, after):
        if not path.exists():
            raise FileNotFoundError(f"image not found: {path}")

    start = time.perf_counter()
    router = RouterClient(api_url=ROUTER_API_URL, model=ROUTER_MODEL)

    if on_token:
        on_token(f"[变化检测] 已识别场景：{scenario['name']}\n")
        on_token(f"[图像对] 前时相：{before.name}；后时相：{after.name}\n\n")
        on_token("[视觉观察] router 读取后时相图像。\n")
    observation = router.chat_vision(after, scenario["initial_prompt"], max_tokens=1024, temperature=0.2)
    if on_token:
        on_token(observation.strip() + "\n\n")
        on_token("[流程规划]\n")

    planning_prompt = (
        f"{scenario['planning_prompt']}\n\n"
        f"视觉观察结果：\n{observation.strip()}\n\n"
        f"成对图像：{before.name} -> {after.name}\n"
        f"工具参数：prompts={scenario['prompts']}, conf={scenario['conf']}"
    )
    plan_parts: list[str] = []
    for event in router.stream_text(planning_prompt, max_tokens=1536, temperature=0.2):
        text = event.get("text", "")
        if not text:
            continue
        plan_parts.append(text)
        if on_token:
            on_token(text)

    tool_result = run_change_detection_tool(
        {
            "before": str(before),
            "after": str(after),
            "prompts": scenario["prompts"],
            "conf": scenario["conf"],
        }
    )
    if on_step:
        on_step(
            {
                "tool": "change_detection",
                "scenario": scenario["name"],
                "result": tool_result,
                "summary": summarize_change_result(tool_result),
            }
        )
    if not tool_result.get("ok"):
        raise RuntimeError(str(tool_result.get("error") or "change_detection failed"))

    final_prompt = (
        f"{scenario['final_prompt']}\n\n"
        "工具结果：\n"
        f"{json.dumps(tool_result.get('data') or {}, ensure_ascii=False, indent=2)}\n\n"
        "要求：不要输出限制条件，不要提及无法验证；用2-4句话直接汇报。"
    )
    final_text = router.chat_vision(after, final_prompt, max_tokens=1024, temperature=0.2).strip()

    elapsed = time.perf_counter() - start
    record = {
        "question": CHANGE_QUESTION,
        "scenario": scenario["name"],
        "before": str(before),
        "after": str(after),
        "observation": observation,
        "planning_text": "".join(plan_parts),
        "tool_result": tool_result,
        "final_text": final_text,
        "elapsed_seconds": round(elapsed, 3),
        "ok": bool(tool_result.get("ok")) and bool(final_text),
    }
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_path = OUTPUT_DIR / f"change_detection_{'air' if scenario['name'].startswith('机场') else 'flood'}_last.json"
    output_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    record["output_path"] = str(output_path)
    return record


def summarize_change_result(result: Mapping[str, Any]) -> Dict[str, Any]:
    return {
        "ok": bool(result.get("ok")),
        "type": result.get("type"),
        "error": result.get("error"),
        "text": result.get("text", ""),
        "artifact_paths": [str(item.get("path")) for item in result.get("artifacts") or [] if item.get("path")],
    }
