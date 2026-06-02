from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from core.model_pool import DEFAULT_MODEL_POOL
from core.router_client import RouterClient
from core.tool_protocol import error_result, success_result

TOOL_NAME = "intelligence_generation"
DEFAULT_FORMAT = "中文军事情报通报"
DEFAULT_USER_PROMPT = "根据图像和前序工具结果形成情报产出。"


def run(args: Dict[str, Any], context: Dict[str, Any] | None = None, models: Any = None) -> Dict[str, Any]:
    image = args.get("image") or args.get("image_path")
    inputs = args.get("inputs") or args.get("analysis_results") or args.get("validated_findings")
    output_format = str(args.get("format") or args.get("output_format") or DEFAULT_FORMAT)
    user_prompt = str(args.get("prompt") or args.get("user_prompt") or args.get("question") or DEFAULT_USER_PROMPT)
    max_tokens = int(args.get("max_tokens", 2048))
    temperature = float(args.get("temperature", 0.2))

    if inputs is None and context:
        inputs = context.get("text_context", "")
    if inputs is None:
        inputs = ""
    if not image:
        return error_result(tool=TOOL_NAME, error="missing required argument: image", result_type="intelligence")
    image_path = Path(str(image))
    if not image_path.exists():
        return error_result(tool=TOOL_NAME, error=f"image not found: {image_path}", result_type="intelligence")

    try:
        client = _router_client(models)
        structured_context = _structured_context(context)
        tool_facts = _derive_tool_facts(user_prompt, structured_context)
        image_understanding = client.chat_vision(
            image_path,
            _build_image_understanding_prompt(user_prompt),
            max_tokens=min(max_tokens, 2048),
            temperature=temperature,
        )
        report = client.chat_vision(
            image_path,
            _build_report_prompt(
                user_prompt=user_prompt,
                image_understanding=image_understanding,
                inputs=inputs,
                structured_context=structured_context,
                tool_facts=tool_facts,
                output_format=output_format,
            ),
            max_tokens=max_tokens,
            temperature=temperature,
        )
    except Exception as exc:
        return error_result(tool=TOOL_NAME, error=str(exc), result_type="intelligence")

    data = {
        "image": str(image_path),
        "user_prompt": user_prompt,
        "image_understanding": image_understanding,
        "input_summary": _stringify(inputs),
        "tool_facts": tool_facts,
        "structured_context": structured_context,
        "output_format": output_format,
        "report": report,
    }
    return success_result(tool=TOOL_NAME, result_type="intelligence", data=data, text=report)


def _build_image_understanding_prompt(user_prompt: str) -> str:
    return (
        "你是具备图像理解能力的军事遥感分析员。请先独立理解当前目标图像，"
        "只记录图像中可见、与任务有关的态势要点。\n"
        f"用户问题：{user_prompt}\n\n"
        "要求：\n"
        "1. 聚焦目标、数量、位置关系、活动迹象、场景布局和异常变化。\n"
        "2. 大图任务若传入的是裁剪局部图，只理解该局部图；普通图则理解整图。\n"
        "3. 不输出可信度、限制条件、免责声明或无法验证事项。\n"
        "4. 不编造图像中不可见的信息。"
    )


def _build_report_prompt(
    user_prompt: str,
    image_understanding: str,
    inputs: Any,
    structured_context: Any,
    tool_facts: str,
    output_format: str,
) -> str:
    return (
        "你是军事参谋军官，正在把遥感图像与工具链结果整理为最终情报产出。"
        "请使用沉稳、直接、面向指挥汇报的中文语气。\n"
        f"用户问题：{user_prompt}\n"
        f"输出格式要求：{output_format}\n\n"
        "VLM对目标图像的先行理解：\n"
        f"{image_understanding.strip()}\n\n"
        "前序工具文字输出（仅融合有文字输出的工具结果；没有文字输出、只有图像产物的工具不作为文字依据）：\n"
        f"{_stringify(inputs)}\n\n"
        "前序工具结构化结果（检测数量、类别、目标框、分割区域和关联结果优先采用）：\n"
        f"{_stringify(structured_context)}\n\n"
        "工具事实摘要（如与VLM理解冲突，优先采用本摘要和结构化结果）：\n"
        f"{tool_facts.strip() or '无额外结构化事实。'}\n\n"
        "成文要求：\n"
        "1. 直接给出情报判断，围绕用户问题组织内容。\n"
        "2. 涉及数量、类别、位置、检测框、分割结果、运动状态或关联关系时，优先使用前序工具结构化结果；VLM理解只作补充，不得覆盖已成功工具的计数和类别。\n"
        "3. 若用户要求统计飞机、船只、港口等目标数量，直接按对应检测工具的检出目标计数回答。\n"
        "4. 可包含态势概述、关键发现、位置/方向/数量/活动判断、指挥关注点或后续建议。\n"
        "5. 语气像军事参谋军官的情报通报，避免聊天式解释。\n"
        "6. 禁止输出“限制条件”“可信度”“置信度”“免责声明”等章节或类似表述。\n"
        "7. 不列举缺乏GPS、缺乏时间戳、无法识别注册号等消极限制项。\n"
        "8. 不编造图像和工具输出之外的信息。"
    )


def _structured_context(context: Dict[str, Any] | None) -> Dict[str, Any]:
    if not context:
        return {}
    structured: Dict[str, Any] = {}
    for tool, result in (context.get("results") or {}).items():
        if tool == TOOL_NAME or not isinstance(result, dict):
            continue
        data = result.get("data") or {}
        item: Dict[str, Any] = {
            "ok": bool(result.get("ok")),
            "type": result.get("type"),
        }
        for key in (
            "detections",
            "segments",
            "ships",
            "wakes",
            "matches",
            "associations",
            "crop_box",
            "source_image",
            "selection_mode",
            "width",
            "height",
            "counts",
            "summary",
        ):
            if key in data:
                item[key] = data[key]
        if result.get("text"):
            item["text"] = result["text"]
        artifacts = result.get("artifacts") or []
        if artifacts:
            item["artifacts"] = [
                {key: artifact.get(key) for key in ("kind", "role", "path") if key in artifact}
                for artifact in artifacts
            ]
        structured[tool] = item
    return structured


def _derive_tool_facts(user_prompt: str, structured_context: Dict[str, Any]) -> str:
    lines: list[str] = []
    class_counts: Dict[str, int] = {}
    tool_counts: Dict[str, Dict[str, int]] = {}

    for tool, item in structured_context.items():
        counts: Dict[str, int] = {}
        for key in ("detections", "segments", "ships", "wakes"):
            values = item.get(key) or []
            if isinstance(values, list):
                if values:
                    lines.append(f"{tool}: {key}={len(values)}")
                for obj in values:
                    if not isinstance(obj, dict):
                        continue
                    label = str(
                        obj.get("class")
                        or obj.get("label")
                        or obj.get("name")
                        or obj.get("category")
                        or key
                    ).strip()
                    if not label:
                        label = key
                    counts[label] = counts.get(label, 0) + 1
                    class_counts[label] = class_counts.get(label, 0) + 1
        if counts:
            tool_counts[tool] = counts
            lines.append(f"{tool}: 类别计数 {json.dumps(counts, ensure_ascii=False)}")

    prompt = user_prompt.lower()
    if any(key in user_prompt for key in ("统计", "数量", "多少", "几")) or "count" in prompt:
        preferred: list[str] = []
        if "飞机" in user_prompt or "airplane" in prompt or "aircraft" in prompt:
            preferred.extend(_matching_count_lines(tool_counts, ("airplane", "aircraft", "plane", "飞机")))
        if "船" in user_prompt or "ship" in prompt or "vessel" in prompt:
            preferred.extend(_matching_count_lines(tool_counts, ("ship", "vessel", "boat", "船")))
        if "港口" in user_prompt or "harbor" in prompt or "port" in prompt:
            preferred.extend(_matching_count_lines(tool_counts, ("harbor", "port", "港口")))
        if preferred:
            lines.insert(0, "计数任务优先事实：" + "；".join(preferred))
        elif class_counts:
            lines.insert(0, "计数任务可用类别汇总：" + json.dumps(class_counts, ensure_ascii=False))

    return "\n".join(lines)


def _matching_count_lines(tool_counts: Dict[str, Dict[str, int]], aliases: tuple[str, ...]) -> list[str]:
    lines: list[str] = []
    for tool, counts in tool_counts.items():
        total = 0
        matched: Dict[str, int] = {}
        for label, count in counts.items():
            label_lower = label.lower()
            if any(alias in label_lower or alias in label for alias in aliases):
                total += count
                matched[label] = count
        if total:
            lines.append(f"{tool}检出{total}个，明细{json.dumps(matched, ensure_ascii=False)}")
    return lines


def _stringify(value: Any) -> str:
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, indent=2)


def _router_client(models: Any) -> RouterClient:
    if models is not None and hasattr(models, "router_client"):
        return models.router_client
    return DEFAULT_MODEL_POOL.router_client
