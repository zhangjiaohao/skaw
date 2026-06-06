from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict

from core.model_pool import DEFAULT_MODEL_POOL
from core.router_client import RouterClient
from core.tool_protocol import error_result, success_result

TOOL_NAME = "intelligence_generation"
DEFAULT_FORMAT = "中文军事情报通报"
DEFAULT_USER_PROMPT = "根据图像和前序工具结果形成情报产出。"
SOUTHWEST_HARBOR_MOTION_QUESTION = "侦察西南角港口附近船只动向"
AREA_REPORT_QUESTION = "汇报该区域情况"
SEMANTIC_PATH = Path(__file__).with_name("Semantic.md")
ONLINE_UPDATE_BEGIN = "<!-- ONLINE_UPDATE_ONCE_BEGIN -->"
ONLINE_UPDATE_END = "<!-- ONLINE_UPDATE_ONCE_END -->"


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
        structured_context = _structured_context(context)
        tool_facts = _derive_tool_facts(user_prompt, structured_context)
        online_rules = _read_online_update_rules()
        if _is_southwest_harbor_motion_task(user_prompt):
            image_understanding = ""
            report = _build_southwest_cross_validation_report(structured_context)
            if online_rules:
                client = _router_client(models)
                report = client.chat_text(
                    _build_online_revision_prompt(
                        user_prompt=user_prompt,
                        draft=report,
                        tool_facts=tool_facts,
                        online_rules=online_rules,
                        output_format=output_format,
                    ),
                    max_tokens=max_tokens,
                    temperature=0.1,
                )
        else:
            client = _router_client(models)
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
                    online_rules=online_rules,
                    output_format=output_format,
                ),
                max_tokens=max_tokens,
                temperature=temperature,
            )
            violations = _report_violations(report, structured_context, user_prompt)
            if violations:
                report = client.chat_text(
                    _build_revision_prompt(
                        user_prompt=user_prompt,
                        draft=report,
                        tool_facts=tool_facts,
                        violations=violations,
                        output_format=output_format,
                    ),
                    max_tokens=max_tokens,
                    temperature=0.1,
                )
        if _is_area_report_task(user_prompt):
            report = _sanitize_area_report(report)
    except Exception as exc:
        return error_result(tool=TOOL_NAME, error=str(exc), result_type="intelligence")

    data = {
        "image": str(image_path),
        "user_prompt": user_prompt,
        "image_understanding": image_understanding,
        "input_summary": _stringify(inputs),
        "tool_facts": tool_facts,
        "online_update_rules": online_rules,
        "report_violations": _report_violations(report, structured_context, user_prompt),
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
    online_rules: str,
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
        f"{_online_rules_section(online_rules)}"
        "成文要求：\n"
        "1. 直接给出情报判断，围绕用户问题组织内容。\n"
        "2. 涉及数量、类别、位置、检测框、分割结果、运动状态或关联关系时，必须优先使用“工具事实摘要”和前序工具结构化结果；VLM理解只作补充，不得覆盖已成功工具的计数和类别。\n"
        "3. 船只数量以ship_detector.ships为准；若存在detection_evaluation.ships，则以detection_evaluation.ships为准；飞机/船机数量以light_ship_airplane_detector.detections为准；港口数量以light_harbor_detector.detections为准。\n"
        "4. ship_motion_state.wakes只代表尾迹候选区域，不得直接写成同数量船只；detection_evaluation.invalid_ships代表被剔除的异常候选，不得计入可信船只数量。\n"
        "5. 不得把不同工具的候选数相加、相减或写成“其余X个目标”；不得根据置信度自行把船只分为主要/其余/高速/常规航行类别。\n"
        "6. 若用户要求统计飞机、船只、港口等目标数量，直接按对应检测工具的检出目标计数回答。\n"
        "7. 可包含态势概述、关键发现、位置/方向/数量/活动判断、指挥关注点或后续建议。\n"
        "8. 语气像军事参谋军官的情报通报，避免聊天式解释。\n"
        "9. 禁止输出“限制条件”“可信度”“置信度”“免责声明”等章节或类似表述。\n"
        "10. 不列举缺乏GPS、缺乏时间戳、无法识别注册号等消极限制项。\n"
        "11. 不编造图像和工具输出之外的信息。\n"
        "12. 不要在正文中复述“不得”“约束”“工具事实”等内部规则措辞。"
        f"{_scenario_specific_requirements(user_prompt)}"
    )


def _build_online_revision_prompt(user_prompt: str, draft: str, tool_facts: str, online_rules: str, output_format: str) -> str:
    return (
        "你是情报文本修订员。请在不改变工具事实的前提下，把在线更新规则融入情报正文。\n"
        f"用户问题：{user_prompt}\n"
        f"输出格式要求：{output_format}\n\n"
        "工具事实：\n"
        f"{tool_facts}\n\n"
        "在线更新规则：\n"
        f"{online_rules.strip()}\n\n"
        "原始情报正文：\n"
        f"{draft}\n\n"
        "修订要求：\n"
        "1. 必须保留原始情报中的硬性数量和交叉验证结论。\n"
        "2. 只能根据在线更新规则补充表达方式或分析角度，不得新增工具事实之外的信息。\n"
        "3. 不要提到“在线更新”“规则”“修订”等内部措辞。\n"
        "4. 直接输出修订后的中文情报正文。"
    )


def _build_revision_prompt(user_prompt: str, draft: str, tool_facts: str, violations: list[str], output_format: str) -> str:
    return (
        "你是情报文本审校员。下面这份初稿违反了工具事实约束，请只依据工具事实修订，"
        "不要再看图、不要新增初稿和工具事实之外的信息。\n"
        f"用户问题：{user_prompt}\n"
        f"输出格式要求：{output_format}\n\n"
        "工具事实约束：\n"
        f"{tool_facts}\n\n"
        "必须修正的问题：\n"
        f"{json.dumps(violations, ensure_ascii=False, indent=2)}\n\n"
        "初稿：\n"
        f"{draft}\n\n"
        "修订要求：\n"
        f"{_revision_rules(user_prompt)}"
        "不要在正文里复述“不得”“不能”“约束”“违规”等审校规则措辞；把这些规则自然转化为准确表述。\n"
        "保持中文情报通报风格，直接输出修订后的正文。"
    )


def _online_rules_section(online_rules: str) -> str:
    if not online_rules.strip():
        return ""
    return (
        "本次在线更新规则（只对本次情报生成生效，优先级高于通用写作要求，但不得覆盖工具事实）：\n"
        f"{online_rules.strip()}\n\n"
    )


def _read_online_update_rules() -> str:
    try:
        text = SEMANTIC_PATH.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""
    pattern = re.compile(
        rf"{re.escape(ONLINE_UPDATE_BEGIN)}\s*(.*?)\s*{re.escape(ONLINE_UPDATE_END)}",
        re.S,
    )
    match = pattern.search(text)
    if not match:
        return ""
    content = match.group(1).strip()
    content = re.sub(r"^##\s*ONLINE_UPDATE_ONCE\s*", "", content).strip()
    return content


def _scenario_specific_requirements(user_prompt: str) -> str:
    if _is_southwest_harbor_motion_task(user_prompt):
        return (
            "\n本场景专用要求：\n"
            "A. 最终船只数量只采用detection_evaluation输出的可信水面船只数量。\n"
            "B. 船只运动状态只采用detection_evaluation与ship_motion_state的空间交叉验证结果："
            "ship wake与可信水面船只区域重叠/邻近，才表述为对应船只有运动迹象。\n"
            "C. ship_detector、light_harbor_detector只作为前序过程结果，不进入最终船只数量和运动状态口径。\n"
            "D. 不要输出“其余X个目标”这类未经过交叉验证的分类。"
        )
    if _is_area_report_task(user_prompt):
        return (
            "\n本场景专用要求：\n"
            "A. 这是区域态势汇报，不是目标数量统计任务。\n"
            "B. 不要输出“共检出N个/共识别N个/数量为N个”等统计式句子。\n"
            "C. 不要输出精确数量，包括阿拉伯数字和中文数字，例如“两艘”“2艘”“两个目标”。\n"
            "D. 可以描述主要目标类型、分布、活动迹象、区域态势和指挥关注点，但避免精确计数。"
        )
    return ""


def _revision_rules(user_prompt: str) -> str:
    if _is_southwest_harbor_motion_task(user_prompt):
        return (
            "1. 船只总数只按detection_evaluation的可信水面船只数量表述。\n"
            "2. 运动船只数量只按可信水面船只与ship wake空间匹配数量表述。\n"
            "3. 不采用ship_detector数量，不采用港口检测数量，不写“其余X个目标”。\n"
        )
    if _is_area_report_task(user_prompt):
        return (
            "1. 删除“共检出N个/共识别N个/数量为N个”等统计句。\n"
            "2. 删除精确目标数量表述，例如“N个目标/N架航空器/N艘船/两艘船/两个目标”。\n"
            "3. 用“多艘/主要目标/左侧目标/右侧目标/区域内目标”等非统计式描述替代。\n"
            "4. 保留区域态势、目标类型、分布特征、活动迹象和指挥关注点。\n"
        )
    return (
        "1. 船只总数只能按ship_detector检出数量表述。\n"
        "2. 尾迹只能表述为尾迹候选区域，不得写成同数量船只正在航行。\n"
        "3. detection_evaluation.invalid_ships只能表述为剔除的异常候选，不得计入确认船只数量。\n"
        "4. 禁止出现“其余X个目标/其余X艘船”等未由工具明确分类的说法。\n"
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
            "valid_ships",
            "invalid_ships",
            "islands",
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


def _report_violations(report: str, structured_context: Dict[str, Any], user_prompt: str) -> list[str]:
    violations: list[str] = []
    if not report:
        return violations

    if _is_area_report_task(user_prompt):
        if re.search(r"(共|总计|合计).{0,8}(检出|识别|检测到|发现).{0,8}\d+\s*(个|架|艘|处)", report):
            violations.append("汇报该区域情况场景不应输出目标数量统计句。")
        if re.search(r"\d+\s*(个|架|艘|处).{0,8}(目标|航空器|飞机|船只)", report):
            violations.append("汇报该区域情况场景应避免精确目标数量表述。")
        if re.search(r"[一二两三四五六七八九十]+\\s*(个|架|艘|处).{0,8}(目标|航空器|飞机|船|船舶)", report):
            violations.append("汇报该区域情况场景应避免中文数字形式的精确目标数量表述。")
        return violations

    if _is_southwest_harbor_motion_task(user_prompt):
        evaluated_ships = (structured_context.get("detection_evaluation") or {}).get("ships") or []
        wakes = (structured_context.get("ship_motion_state") or {}).get("wakes") or []
        if not isinstance(evaluated_ships, list):
            evaluated_ships = []
        if not isinstance(wakes, list):
            wakes = []
        matched_count = len({match["ship_index"] for match in _match_ship_wakes(evaluated_ships, wakes)})
        if "ship_detector" in report or "船只检测" in report:
            violations.append("西南角港口动向场景最终结论不应采信或引用ship_detector数量。")
        detector_ships = (structured_context.get("ship_detector") or {}).get("ships") or []
        if isinstance(detector_ships, list) and len(detector_ships) != len(evaluated_ships):
            if re.search(rf"{len(detector_ships)}\s*(个|艘).{{0,8}}(船|目标)", report):
                violations.append(
                    f"报告使用了ship_detector的{len(detector_ships)}个船只候选数量；"
                    f"本场景船只数量应按detection_evaluation的{len(evaluated_ships)}个可信水面船只。"
                )
        if re.search(r"其余\s*\d+\s*(个|艘)", report):
            violations.append("报告出现“其余X个/艘”分类，但本场景只应给出可信水面船只总数和wake匹配数量。")
        if matched_count and re.search(rf"{len(wakes)}\s*(艘|个)\s*(船只|目标|舰船).{{0,18}}(航行|高速|中速|常规|机动|通过)", report) and len(wakes) != matched_count:
            violations.append("报告把wake数量直接写成运动船只数量；应按可信水面船只与wake空间匹配数量表述。")
        for number_text in re.findall(r"(\d+)\s*(?:个|艘)\s*(?:目标|船只|舰船).{0,18}(?:高速|机动|航行|运动|有运动迹象)", report):
            try:
                number = int(number_text)
            except ValueError:
                continue
            if number != matched_count:
                violations.append(f"报告写成{number}个运动目标，但交叉验证匹配数量为{matched_count}个。")
                break
        return violations

    ship_detector = structured_context.get("ship_detector") or {}
    has_ship_detector = isinstance(ship_detector.get("ships") or ship_detector.get("segments"), list)
    wakes = (structured_context.get("ship_motion_state") or {}).get("wakes") or []
    evaluated_ships = (structured_context.get("detection_evaluation") or {}).get("ships") or []

    if has_ship_detector and re.search(r"其余\s*\d+\s*(个|艘)", report):
        violations.append("报告出现“其余X个/艘”分类，但工具没有提供这种船只分类；必须删除或改为中性表述。")

    if isinstance(wakes, list) and wakes:
        wake_count = len(wakes)
        wake_count_pattern = rf"{wake_count}\s*(艘|个)\s*(船只|目标|舰船)?.{{0,18}}(航行|高速|中速|常规|机动|通过)"
        if re.search(wake_count_pattern, report):
            violations.append(
                f"报告把{wake_count}个尾迹候选区域直接解释为{wake_count}艘/个船只目标的运动状态；"
                "尾迹数量不得直接改写为船只数量。"
            )

    if isinstance(evaluated_ships, list) and evaluated_ships:
        evaluated_count = len(evaluated_ships)
        corr_pattern = rf"(检测评估|detection_evaluation).{{0,30}}{evaluated_count}\s*(个|艘).{{0,20}}(异常|剔除)"
        if re.search(corr_pattern, report, flags=re.I):
            violations.append(
                "报告混淆了检测评估的可信船只和异常剔除候选；"
                "最终船只数量只能采用detection_evaluation.ships。"
            )

    return violations


def _is_southwest_harbor_motion_task(user_prompt: str) -> bool:
    normalized = user_prompt.strip()
    return normalized == SOUTHWEST_HARBOR_MOTION_QUESTION or (
        "西南角" in normalized and "港口" in normalized and "船" in normalized and "动向" in normalized
    )


def _is_area_report_task(user_prompt: str) -> bool:
    return user_prompt.strip() == AREA_REPORT_QUESTION


def _sanitize_area_report(report: str) -> str:
    replacements = {
        "两艘": "多艘",
        "两船": "目标船舶",
        "2艘": "多艘",
        "两个目标": "主要目标",
        "2个目标": "主要目标",
        "两个候选区域": "候选区域",
        "2个候选区域": "候选区域",
    }
    text = report
    for old, new in replacements.items():
        text = text.replace(old, new)
    text = re.sub(r"[^。\n]*(共|总计|合计).{0,8}(检出|识别|检测到|发现).{0,20}\d+\s*(个|架|艘|处)[^。\n]*。?", "", text)
    return text


def _derive_tool_facts(user_prompt: str, structured_context: Dict[str, Any]) -> str:
    lines: list[str] = []
    class_counts: Dict[str, int] = {}
    tool_counts: Dict[str, Dict[str, int]] = {}

    priority_lines = _authoritative_fact_lines(structured_context, user_prompt)
    if priority_lines:
        lines.extend(priority_lines)
        if _is_southwest_harbor_motion_task(user_prompt):
            return "\n".join(lines)

    for tool, item in structured_context.items():
        counts: Dict[str, int] = {}
        for key in ("detections", "segments", "ships", "valid_ships", "invalid_ships", "islands", "wakes"):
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


def _authoritative_fact_lines(structured_context: Dict[str, Any], user_prompt: str) -> list[str]:
    if _is_southwest_harbor_motion_task(user_prompt):
        return _southwest_cross_validation_fact_lines(structured_context)

    lines: list[str] = []
    ship_detector = structured_context.get("ship_detector") or {}
    ships = ship_detector.get("ships") or ship_detector.get("segments") or []
    if isinstance(ships, list):
        lines.append(f"硬性数量约束：ship_detector检出船只候选目标{len(ships)}个；最终报告中的船只总数不得超过或偏离该数。")
        lines.extend(_target_box_lines("ship_detector船只目标", ships))

    light_ship_airplane = structured_context.get("light_ship_airplane_detector") or {}
    detections = light_ship_airplane.get("detections") or []
    if isinstance(detections, list) and detections:
        class_counts: Dict[str, int] = {}
        for item in detections:
            if not isinstance(item, dict):
                continue
            label = str(item.get("class") or item.get("label") or "target")
            class_counts[label] = class_counts.get(label, 0) + 1
        lines.append(f"硬性数量约束：light_ship_airplane_detector类别计数 {json.dumps(class_counts, ensure_ascii=False)}。")
        lines.extend(_target_box_lines("light_ship_airplane_detector目标", detections))

    harbor = structured_context.get("light_harbor_detector") or {}
    harbor_detections = harbor.get("detections") or []
    if isinstance(harbor_detections, list) and harbor_detections:
        lines.append(f"硬性数量约束：light_harbor_detector检出港口候选目标{len(harbor_detections)}个。")
        lines.extend(_target_box_lines("light_harbor_detector港口目标", harbor_detections))

    wakes = (structured_context.get("ship_motion_state") or {}).get("wakes") or []
    if isinstance(wakes, list):
        lines.append(f"解释约束：ship_motion_state检出尾迹候选区域{len(wakes)}个；这是尾迹数量，不得直接改写为船只数量。")
        lines.extend(_target_box_lines("ship_motion_state尾迹区域", wakes))

    evaluated_ships = (structured_context.get("detection_evaluation") or {}).get("ships") or []
    invalid_ships = (structured_context.get("detection_evaluation") or {}).get("invalid_ships") or []
    islands = (structured_context.get("detection_evaluation") or {}).get("islands") or []
    if isinstance(evaluated_ships, list):
        lines.append(
            f"检测评估约束：detection_evaluation保留可信水面船只{len(evaluated_ships)}个；"
            f"剔除岛屿内异常船只{len(invalid_ships) if isinstance(invalid_ships, list) else 0}个；"
            f"检测到island区域{len(islands) if isinstance(islands, list) else 0}个。"
        )
        lines.extend(_target_box_lines("detection_evaluation可信船只", evaluated_ships))

    return lines


def _southwest_cross_validation_fact_lines(structured_context: Dict[str, Any]) -> list[str]:
    lines: list[str] = []
    raw_evaluated_ships = (structured_context.get("detection_evaluation") or {}).get("ships") or []
    invalid_ships = (structured_context.get("detection_evaluation") or {}).get("invalid_ships") or []
    islands = (structured_context.get("detection_evaluation") or {}).get("islands") or []
    wakes = (structured_context.get("ship_motion_state") or {}).get("wakes") or []
    if not isinstance(raw_evaluated_ships, list):
        raw_evaluated_ships = []
    if not isinstance(invalid_ships, list):
        invalid_ships = []
    if not isinstance(islands, list):
        islands = []
    if not isinstance(wakes, list):
        wakes = []
    evaluated_ships = _dedupe_targets(raw_evaluated_ships)

    matches = _match_ship_wakes(evaluated_ships, wakes)
    moving_ship_indices = sorted({match["ship_index"] for match in matches})
    stationary_count = max(0, len(evaluated_ships) - len(moving_ship_indices))

    lines.append("西南角港口动向场景交叉验证口径：只采信detection_evaluation与ship_motion_state。")
    lines.append(f"检测评估结论：SAM3检出island区域{len(islands)}个，剔除岛屿内异常船只{len(invalid_ships)}个。")
    if len(raw_evaluated_ships) != len(evaluated_ships):
        lines.append(f"交叉验证预处理：detection_evaluation原始可信船只{len(raw_evaluated_ships)}个，去重后{len(evaluated_ships)}个。")
    lines.append(f"交叉验证结论：detection_evaluation去重后可信水面船只{len(evaluated_ships)}个，作为船只数量。")
    lines.append(f"交叉验证结论：ship_motion_state检出ship wake区域{len(wakes)}个。")
    lines.append(
        f"交叉验证结论：{len(moving_ship_indices)}个可信水面船只区域与ship wake空间匹配，"
        f"判定为有运动迹象；{stationary_count}个可信水面船只区域未匹配wake。"
    )
    if matches:
        lines.append(f"匹配关系：{json.dumps(matches, ensure_ascii=False)}")
    lines.extend(_target_box_lines("detection_evaluation可信船只", evaluated_ships))
    lines.extend(_target_box_lines("ship_motion_state尾迹区域", wakes))
    return lines


def _build_southwest_cross_validation_report(structured_context: Dict[str, Any]) -> str:
    raw_evaluated_ships = (structured_context.get("detection_evaluation") or {}).get("ships") or []
    invalid_ships = (structured_context.get("detection_evaluation") or {}).get("invalid_ships") or []
    wakes = (structured_context.get("ship_motion_state") or {}).get("wakes") or []
    if not isinstance(raw_evaluated_ships, list):
        raw_evaluated_ships = []
    if not isinstance(invalid_ships, list):
        invalid_ships = []
    if not isinstance(wakes, list):
        wakes = []
    evaluated_ships = _dedupe_targets(raw_evaluated_ships)
    matches = _match_ship_wakes(evaluated_ships, wakes)
    moving_count = len({match["ship_index"] for match in matches})
    still_count = max(0, len(evaluated_ships) - moving_count)
    return (
        "**情报通报：西南角港口附近船只动向**\n\n"
        "**一、交叉验证结果**\n"
        f"基于检测评估工具的岛屿复核结果，已剔除 **{len(invalid_ships)} 个**落入island内的异常船只候选，"
        f"去重后确认该区域有 **{len(evaluated_ships)} 艘**可信水面船只。"
        f"ship_motion_state 检出 **{len(wakes)} 个**船只尾迹区域；经与可信水面船只区域一对一空间匹配，"
        f"其中 **{moving_count} 艘船**与尾迹匹配，判定为正在运动。\n\n"
        "**二、态势判断**\n"
        f"该区域共有 **{len(evaluated_ships)} 艘**可信船只，其中 **{moving_count} 艘在运动**。"
        f"{still_count} 艘未匹配到明显尾迹，暂按无显著运动迹象处理。\n\n"
        "**三、关注建议**\n"
        "建议重点跟踪已匹配尾迹的运动船只，持续观察其航向变化及是否接近港口水域。"
    )


def _dedupe_targets(items: list[Any], iou_threshold: float = 0.3) -> list[Dict[str, Any]]:
    candidates = [item for item in items if isinstance(item, dict) and _box_from_item(item)]
    candidates.sort(key=lambda item: float(item.get("confidence") or 0.0), reverse=True)
    kept: list[Dict[str, Any]] = []
    for item in candidates:
        box = _box_from_item(item)
        if not box:
            continue
        duplicate = False
        for existing in kept:
            existing_box = _box_from_item(existing)
            if existing_box and _iou(box, existing_box) >= iou_threshold:
                duplicate = True
                break
        if not duplicate:
            kept.append(item)
    return kept


def _match_ship_wakes(ships: list[Any], wakes: list[Any]) -> list[Dict[str, Any]]:
    candidates: list[Dict[str, Any]] = []
    for ship_index, ship in enumerate(ships, start=1):
        if not isinstance(ship, dict):
            continue
        ship_box = _box_from_item(ship)
        if not ship_box:
            continue
        for wake_index, wake in enumerate(wakes, start=1):
            if not isinstance(wake, dict):
                continue
            wake_box = _box_from_item(wake)
            if not wake_box:
                continue
            score = _association_score(ship_box, wake_box)
            if score <= 0:
                continue
            candidates.append({"ship_index": ship_index, "wake_index": wake_index, "score": round(score, 4)})
    matches: list[Dict[str, Any]] = []
    used_ships: set[int] = set()
    used_wakes: set[int] = set()
    for candidate in sorted(candidates, key=lambda item: item["score"], reverse=True):
        ship_index = int(candidate["ship_index"])
        wake_index = int(candidate["wake_index"])
        if ship_index in used_ships or wake_index in used_wakes:
            continue
        matches.append(candidate)
        used_ships.add(ship_index)
        used_wakes.add(wake_index)
    return matches


def _box_from_item(item: Dict[str, Any]) -> list[float] | None:
    box = item.get("box")
    if not isinstance(box, list) or len(box) != 4:
        return None
    try:
        x1, y1, x2, y2 = [float(value) for value in box]
    except (TypeError, ValueError):
        return None
    if x2 <= x1 or y2 <= y1:
        return None
    return [x1, y1, x2, y2]


def _association_score(box_a: list[float], box_b: list[float]) -> float:
    inter = _intersection_area(box_a, box_b)
    area_a = _area(box_a)
    area_b = _area(box_b)
    if area_a <= 0 or area_b <= 0:
        return 0.0
    if inter > 0:
        return inter / min(area_a, area_b)
    ax = (box_a[0] + box_a[2]) / 2
    ay = (box_a[1] + box_a[3]) / 2
    bx = (box_b[0] + box_b[2]) / 2
    by = (box_b[1] + box_b[3]) / 2
    distance = ((ax - bx) ** 2 + (ay - by) ** 2) ** 0.5
    scale = max(box_a[2] - box_a[0], box_a[3] - box_a[1], box_b[2] - box_b[0], box_b[3] - box_b[1])
    return 0.25 if scale > 0 and distance <= scale * 0.75 else 0.0


def _intersection_area(box_a: list[float], box_b: list[float]) -> float:
    x1 = max(box_a[0], box_b[0])
    y1 = max(box_a[1], box_b[1])
    x2 = min(box_a[2], box_b[2])
    y2 = min(box_a[3], box_b[3])
    return max(0.0, x2 - x1) * max(0.0, y2 - y1)


def _area(box: list[float]) -> float:
    return max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1])


def _iou(box_a: list[float], box_b: list[float]) -> float:
    inter = _intersection_area(box_a, box_b)
    union = _area(box_a) + _area(box_b) - inter
    return inter / union if union > 0 else 0.0


def _target_box_lines(prefix: str, items: list[Any], limit: int = 20) -> list[str]:
    lines: list[str] = []
    for index, item in enumerate(items[:limit], start=1):
        if not isinstance(item, dict):
            continue
        label = item.get("class") or item.get("label") or item.get("name") or "target"
        box = item.get("box")
        center = item.get("center")
        confidence = item.get("confidence")
        parts = [f"{prefix}{index}: class={label}"]
        if box is not None:
            parts.append(f"box={box}")
        if center is not None:
            parts.append(f"center={center}")
        if confidence is not None:
            parts.append(f"confidence={confidence}")
        lines.append("，".join(parts))
    if len(items) > limit:
        lines.append(f"{prefix}: 其余{len(items) - limit}项略。")
    return lines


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
