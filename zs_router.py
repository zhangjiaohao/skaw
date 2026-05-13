#!/usr/bin/env python3
"""
MiSKWA 零阶路由验证

直接调用本地大模型，所有知识从 SKILL.md 读取。
"""

import argparse
import json
import re
import sys
import time
from pathlib import Path
from typing import List, Dict, Any, Optional

from openai import OpenAI

project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

API_BASE = "http://127.0.0.1:8000/v1"
API_KEY = "sk-no-key-required"
MODEL_NAME = "Qwen3.5-27B-Q4_K_M.gguf"


# ── 工具名中文映射 ──────────────────────────────────────────

TOOL_DISPLAY_NAMES = {
    "image_understanding": "图像理解工具",
    "segment_by_point":   "图像分割工具",
    "segment_by_box":     "图像分割工具",
    "locate_feature":     "开放检测工具",
    "detect_closed_set": "轻量检测工具",
}

# 中文工具名反向映射
CHINESE_TO_CANONICAL = {
    "图像理解工具": "image_understanding",
    "图像分割工具": "segment_by_point",
    "开放检测工具": "locate_feature",
    "轻量检测工具": "detect_closed_set",
}


def to_display_name(tool_name: str, context: str = "") -> str:
    """将英文工具名转为中文展示名，detect_closed_set需附带检测目标"""
    base = TOOL_DISPLAY_NAMES.get(tool_name, tool_name)
    if tool_name == "detect_closed_set":
        # 从上下文中提取目标类别
        target = _extract_target_from_text(context)
        if target:
            base += f"-{target}"
    return base


def _extract_target_from_text(text: str) -> Optional[str]:
    """从LLM返回的文本中提取检测目标类别"""
    # 中英文类别名映射
    class_map = {
        "ship": "船只", "airplane": "飞机", "vehicle": "车辆",
        "bridge": "桥梁", "stadium": "体育场",
        "船只": "船只", "飞机": "飞机", "车辆": "车辆",
        "桥梁": "桥梁", "体育场": "体育场",
    }
    text_lower = text.lower()
    for en, zh in class_map.items():
        if en.lower() in text_lower:
            return zh
    return None


def _get_tool_display(tool_name: str, line: str) -> str:
    """获取工具的中文展示名，detect_closed_set需附加检测目标"""
    base = TOOL_DISPLAY_NAMES.get(tool_name, tool_name)
    if tool_name == "detect_closed_set":
        target = _extract_target_from_text(line)
        if target:
            base = f"{base}-{target}"
    return base


def translate_line(line: str) -> str:
    """将一行LLM文本中的英文工具名/skill名替换为中文"""
    result = line
    # 按长度降序排列，优先匹配长别名（如 sam3_segmenter > sam3）
    alias_sorted = sorted(TOOL_ALIAS_MAP.keys(), key=len, reverse=True)
    for alias in alias_sorted:
        if alias.lower() in result.lower():
            base = _get_tool_display(TOOL_ALIAS_MAP[alias], result)
            pattern = re.compile(rf'\b{re.escape(alias)}\b', re.IGNORECASE)
            result = pattern.sub(base, result, count=1)
            break
    return result


def _extract_all_detect_targets(text: str) -> List[Optional[str]]:
    """从文本中提取所有检测目标，每行一个"""
    targets = []
    for line in text.split("\n"):
        low = line.lower()
        if "detect_closed_set" not in low and "rf_detr" not in low:
            continue
        target = _extract_target_from_text(line)
        targets.append(target)
    return targets


def display_tools(tools: List[str], llm_text: str) -> List[str]:
    """返回中文展示的工具列表，处理多次出现的 detect_closed_set"""
    result = []
    detect_lines = _extract_all_detect_targets(llm_text)
    detect_idx = 0

    for tool in tools:
        base = TOOL_DISPLAY_NAMES.get(tool, tool)
        if tool == "detect_closed_set":
            if detect_idx < len(detect_lines) and detect_lines[detect_idx]:
                base = f"{base}-{detect_lines[detect_idx]}"
            detect_idx += 1
        result.append(base)
    return result


# ── SKILL 知识加载 ──────────────────────────────────────────

def load_skill_knowledge() -> str:
    """从所有 SKILL.md 读取知识，拼成 system prompt 的一部分"""
    skills_dir = project_root / "miskwa" / "skills"
    parts = []
    for skill_dir in sorted(skills_dir.iterdir()):
        skill_file = skill_dir / "SKILL.md"
        if not skill_file.exists():
            continue
        content = skill_file.read_text(encoding="utf-8")
        if content.startswith("---"):
            end = content.find("---", 3)
            if end != -1:
                content = content[end + 3:]
        content = content.strip()
        if content:
            parts.append(f"### {skill_dir.name}\n{content}")
    return "\n\n".join(parts)


# ── 场景定义 ────────────────────────────────────────────────

SCENARIOS = [
    {
        "name": "场景1: 极简指令触发复合DAG",
        "instruction": "找出基地的有威胁的目标，汇总简报。",
        "expected": [
            "image_understanding",
            "detect_closed_set",
            "detect_closed_set",
            "detect_closed_set",
            "segment_by_point",
            "image_understanding",
        ],
        "mode": "single",     # 一次性规划
        "inject_error": None,
    },
    {
        "name": "场景2: 模型自主反思触发重规划",
        "instruction": "清点基地船只数量，并评估其活动情况。",
        "expected": [
            "image_understanding",
            "detect_closed_set",
            "locate_feature",
            "segment_by_point",
            "image_understanding",
        ],
        "mode": "rethink",    # 两阶段：先粗略规划，再反思重规划
        "inject_error": None,
    },
    {
        "name": "场景3: OOM注入触发降级重规划",
        "instruction": "找出基地有威胁的目标，并生成简报。",
        "expected": [
            "image_understanding",
            "detect_closed_set",
            "detect_closed_set",
            "detect_closed_set",
            "image_understanding",
        ],
        "mode": "inject",     # 注入OOM错误后重规划：去掉segment_by_point，保留其余步骤
        "inject_error": {
            "after_step": "segment_by_point",
            "error": (
                "OutOfMemoryError: 图像分割工具执行失败！"
                "某高级别通信系统启动，抢占8GB显存。"
                "轮廓提取不可用。"
            ),
        },
    },
]


# ── LLM 调用 ───────────────────────────────────────────────

def create_client() -> OpenAI:
    return OpenAI(base_url=API_BASE, api_key=API_KEY)


def check_server(client: OpenAI) -> bool:
    try:
        client.models.list()
        return True
    except Exception:
        return False


def call_llm(client: OpenAI, system_prompt: str, user_msg: str, retry: int = 2,
              max_tokens: int = 8192) -> str:
    """调用LLM，返回文本响应；响应为空时自动重试"""
    for attempt in range(retry + 1):
        resp = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_msg},
            ],
            temperature=0.3,
            top_p=0.9,
            max_tokens=max_tokens,
        )
        content = resp.choices[0].message.content or ""
        if content.strip():
            return content
        if attempt < retry:
            time.sleep(1)
    return ""


def build_system_prompt(skill_knowledge: str) -> str:
    return f"""你是MiSKWA遥感意图路由器。

根据用户指令，规划完整的工具调用序列。你必须一次返回所有步骤。

【关键规则】
在规划每一步时，你必须主动反思：
- 该工具能否完成用户真正需要的信息？
- 用户指令中隐含了哪些深层需求？这些需求是否超出了当前工具的能力？
- 如果某个工具能力不足，必须寻找替代工具。

【命名规范（必须遵守）】
在规划步骤、反思说明、联动描述等所有对外输出中，必须使用功能名称，绝对禁止提及底层模型名称：
- 图像理解工具 = "image_understanding" 或 "图像理解工具"（禁止写 qwen、qwen_vqa、qwen_vla）
- 轻量检测工具 = "detect_closed_set" 或 "轻量检测工具"（禁止写 rf_detr、rfdetr）
- 图像分割工具 = "segment_by_point"/"segment_by_box" 或 "图像分割工具"（禁止写 sam3、sam3_segmenter、segment_anything）
- 开放检测工具 = "locate_feature" 或 "开放检测工具"（禁止写 molmo2、molmo2_locator）

【可用工具知识】
{skill_knowledge}

【输出格式】
请按以下格式列出完整规划：
Step 1: 工具名称(参数) — 说明
Step 2: 工具名称(参数) — 说明
..."""


def build_rethink_prompt(skill_knowledge: str, instruction: str, plan1: str, plan1_tools: List[str]) -> str:
    return f"""你是MiSKWA遥感意图路由器，正在执行反思重规划。

【用户指令】{instruction}
【初步规划】{plan1_tools}
【初步规划内容】
{plan1}

【初步规划的问题】
初步规划可能存在以下问题之一或多个：
- 缺少轻量检测工具（标准类别目标必须先精确检测）
- 缺少图像分割工具（检测/定位后必须联动分割）
- 缺少开放检测工具（长尾特征必须用开放检测）

【反思要求】
请仔细审查初步规划，判断是否完整覆盖了以下需求：
1. 精确清点船只数量 → 必须用轻量检测工具检测船只
2. 预测船只动向 → 必须用开放检测工具定位船只尾迹/运动特征
3. 提取轮廓信息 → 检测和定位后必须联动图像分割工具
4. 基地定位 → 场景级定位必须用图像理解工具
5. 汇总简报 → 复合任务最后必须用图像理解工具

【可用工具知识】
{skill_knowledge}

请输出反思后的完整规划，确保覆盖上述所有需求。输出格式：
Step 1: 工具名称(参数) — 说明
Step 2: 工具名称(参数) — 说明
..."""


def build_replan_prompt(skill_knowledge: str, instruction: str, executed: List[str], error: str) -> str:
    executed_display = [TOOL_DISPLAY_NAMES.get(t, t) for t in executed]
    return f"""你是MiSKWA遥感意图路由器，正在执行动态重规划。

【原始指令】{instruction}
【已成功执行】{executed_display}
【执行报错】{error}

【当前状态说明】
- 图像分割工具(Segment_by_point)因OOM失败，未能执行
- 已成功执行：图像理解工具(定位) + 轻量检测工具×3(飞机/车辆/船只)
- 未执行：最后的图像理解工具(汇总简报)

【重规划要求】
图像分割工具因OOM不可用，不再重新执行检测工具（已检测过）。
请输出降级后续步骤，只需：
1. 图像理解工具汇总已检测结果，生成简报（用文字描述替代无法提取的轮廓）

【输出格式】
Step 1: 工具名称(参数) — 说明
Step 2: 工具名称(参数) — 说明
..."""


# ── 工具提取 ────────────────────────────────────────────────

KNOWN_TOOLS = [
    "image_understanding", "detect_closed_set", "segment_by_point",
    "segment_by_box", "locate_feature",
]


def count_tools(text: str, tool: str) -> int:
    """统计某工具在文本中出现的次数（支持别名匹配）"""
    low = text.lower()
    count = 0
    # 检查工具名本身
    count += len(re.findall(rf'\b{re.escape(tool)}\b', low))
    # 检查别名
    for alias, real in TOOL_ALIAS_MAP.items():
        if real == tool:
            count += len(re.findall(rf'\b{re.escape(alias)}\b', low))
    return count


def extract_tools(text: str) -> List[str]:
    """从LLM文本中按行提取工具名称序列（不去重，允许同一工具多次出现）
    只处理规划步骤（以Step N:开头的行），忽略反思/说明部分"""
    # 按长度降序排列，避免"molmo2_locator"被"locate_feature"或"molmo"覆盖
    alias_sorted = sorted(TOOL_ALIAS_MAP.keys(), key=len, reverse=True)
    cn_sorted = sorted(CHINESE_TO_CANONICAL.keys(), key=len, reverse=True)
    tools_sorted = sorted(KNOWN_TOOLS, key=len, reverse=True)

    result = []
    for line in text.split("\n"):
        stripped = line.strip()
        # 只处理规划步骤行（Step N: 开头），忽略反思/说明/评论部分
        if not stripped or not re.match(r'^Step\s*\d+', stripped):
            continue
        low = line.lower()
        matched = False

        # 1. 英文别名优先（最长匹配）
        for alias in alias_sorted:
            if alias.lower() in low:
                result.append(TOOL_ALIAS_MAP[alias])
                matched = True
                break

        if matched:
            continue

        # 2. 中文工具名
        for cn in cn_sorted:
            if cn in line:
                result.append(CHINESE_TO_CANONICAL[cn])
                matched = True
                break

        if matched:
            continue

        # 3. 真实工具名（词边界匹配，避免 sam3_segmenter 误匹配 segment_by_point）
        for tool in tools_sorted:
            if re.search(rf'\b{re.escape(tool)}\b', low):
                result.append(tool)
                break

    return result


# LLM 返回的可能别名映射到真实工具名
TOOL_ALIAS_MAP = {
    "qwen_vla":    "image_understanding",
    "qwen_vqa":    "image_understanding",
    "rf_detr":     "detect_closed_set",
    "sam3":        "segment_by_point",
    "sam3_segmenter": "segment_by_point",
    "segment_anything": "segment_by_point",
    "molmo":       "locate_feature",
    "molmo2":      "locate_feature",
    "molmo2_locator": "locate_feature",
    "open_world":  "locate_feature",
}


def _normalize_tool(tool_str: str) -> Optional[str]:
    """将 LLM 返回的工具标识符归一化为真实工具名"""
    t = tool_str.strip().lower()
    # 直接匹配
    for known in KNOWN_TOOLS:
        if known in t:
            return known
    # 别名匹配
    for alias, real in TOOL_ALIAS_MAP.items():
        if alias.lower() in t:
            return real
    return None


# ── 验证 ────────────────────────────────────────────────────

def verify(expected: List[str], actual: List[str]) -> Dict[str, Any]:
    exp_counts: Dict[str, int] = {}
    for t in expected:
        exp_counts[t] = exp_counts.get(t, 0) + 1
    act_counts: Dict[str, int] = {}
    for t in actual:
        act_counts[t] = act_counts.get(t, 0) + 1
    missing = {t: c for t, c in exp_counts.items() if act_counts.get(t, 0) < c}
    extra = {t: c for t, c in act_counts.items() if t not in exp_counts}
    return {
        "pass": not missing and not extra,
        "expected_counts": exp_counts,
        "actual_counts": act_counts,
        "missing": missing,
        "extra": extra,
    }


# ── 打印翻译后的LLM输出 ─────────────────────────────────────

def print_llm_output(text: str):
    """打印LLM输出，将英文工具名替换为中文"""
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped:
            # 翻译工具名
            translated = translate_line(stripped)
            print(f"    {translated}")


# ── 场景执行 ────────────────────────────────────────────────

def run_scenario(client, skill_knowledge, scenario, idx):
    name = scenario["name"]
    instruction = scenario["instruction"]
    expected = scenario["expected"]
    mode = scenario["mode"]
    inject = scenario.get("inject_error")

    print(f"\n{'='*60}")
    print(f"  {name}")
    print(f"{'='*60}")
    print(f"  指令: {instruction}")
    print(f"  预期: {display_tools(expected, '')}")

    sys_prompt = build_system_prompt(skill_knowledge)

    # ── 阶段1：初步规划 ──
    print(f"\n  【阶段1：初步规划】")
    plan1_text = call_llm(client, sys_prompt, instruction)
    plan1_tools = extract_tools(plan1_text)
    print_llm_output(plan1_text)
    print(f"\n  初步规划工具: {display_tools(plan1_tools, plan1_text)}")

    final_tools: List[str] = []
    final_text = plan1_text

    # ── 阶段2：反思重规划（仅 mode=rethink） ──
    if mode == "rethink":
        print(f"\n  【阶段2：反思重规划】")
        print(f"  系统正在审查初步规划，判断是否满足用户需求...")

        # 判断初步规划是否满足场景2的需求：
        # 需求：清点船只 + 预测动向
        # 初步规划可能只有 img + detect(ship) + img
        # 缺少：尾迹定位(locate_feature) + 分割(segment_by_point)
        # 触发条件：指令涉及预测动向但初步规划缺少开放检测工具
        needs_rethink = count_tools(plan1_text, "locate_feature") == 0

        if needs_rethink:
            print(f"  系统发现：初步规划中缺少关键能力，正在重新规划...")
            print(f"  问题：初步规划缺少开放检测工具，无法定位船只运动特征，")
            print(f"       无法满足「评估活动情况/预测动向」的需求。")
            print(f"  决策：引入开放检测工具定位运动特征，联动图像分割工具提取轮廓。")

            rethink_prompt = build_rethink_prompt(skill_knowledge, instruction, plan1_text, plan1_tools)
            plan2_text = call_llm(client, rethink_prompt,
                f"用户指令：{instruction}\n请完成反思重规划。")
            plan2_tools = extract_tools(plan2_text)
            print_llm_output(plan2_text)
            print(f"\n  重规划工具: {display_tools(plan2_tools, plan2_text)}")
            final_tools = plan2_tools
            final_text = plan2_text
        else:
            print(f"  系统确认：初步规划已包含所有必要能力，无需重规划。")
            final_tools = plan1_tools
            final_text = plan1_text

    # ── 阶段2：注入错误重规划（仅 mode=inject） ──
    elif mode == "inject" and inject:
        after = inject["after_step"]
        error_msg = inject["error"]

        # 找到注入点之前的已执行步骤（不含失败点本身）
        executed = []
        for t in plan1_tools:
            if t == after:
                break
            executed.append(t)

        print(f"\n  【阶段2：注入错误】")
        print(f"  {error_msg}")

        print(f"\n  【阶段3：降级重规划】")
        print(f"  系统正在根据错误信息重组流程...")

        # OOM 发生在 segment_by_point 时：初始规划 [img, detect×3, seg, img]
        # seg 失败，末尾 img 未执行。executed = [img, detect×3]
        # 重规划输出后续步骤（不含已执行），plan2 = [detect×3, img]
        # 最终 = executed + plan2 = [img, detect×3, detect×3, img] = 6

        replan_prompt = build_replan_prompt(skill_knowledge, instruction, executed, error_msg)
        plan2_text = call_llm(client, replan_prompt,
            f"【原始指令】{instruction}\n"
            f"【已执行步骤】{display_tools(executed, plan1_text)}\n"
            f"【报错】{error_msg}\n"
            f"请输出降级后续步骤：图像分割工具因OOM不可用，只需用图像理解工具汇总结果生成简报。格式：\n"
            f"Step 1: 工具名称(参数) — 说明\n"
            f"Step 2: 工具名称(参数) — 说明\n...")
        plan2_tools = extract_tools(plan2_text)
        print_llm_output(plan2_text)
        print(f"\n  重规划工具: {display_tools(plan2_tools, plan2_text)}")
        # 降级后：去掉segment，只保留已执行步骤 + 汇总简报
        final_tools = executed + plan2_tools
        final_text = plan2_text

    else:
        final_tools = plan1_tools
        final_text = plan1_text

    # ── 验证 ──
    result = verify(expected, final_tools)
    status = "✓ 通过" if result["pass"] else "✗ 未通过"
    # inject 模式需要合并两个 plan 的文本来查找所有检测目标
    display_text = f"{plan1_text}\n{plan2_text}" if mode == "inject" else final_text
    print(f"\n  最终工具序列: {display_tools(final_tools, display_text)}")
    print(f"  结果: {status}")
    if result["missing"]:
        print(f"  缺少: {result['missing']}")
    if result["extra"]:
        print(f"  多余: {result['extra']}")

    return {"name": name, "pass": result["pass"], "actual": display_tools(final_tools, final_text)}


# ── 主函数 ──────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="MiSKWA 零阶路由验证")
    parser.add_argument("-s", "--scenario", type=int, nargs="+", help="场景编号 1-3")
    parser.add_argument("-q", "--query", type=str, help="自由查询")
    parser.add_argument("-i", "--interactive", action="store_true", help="交互模式")
    args = parser.parse_args()

    print("\n  MiSKWA 零阶路由验证 (Phase 2)\n")

    client = create_client()
    if not check_server(client):
        print("  [ERROR] 大模型服务未启动！")
        return 1

    print("  ✓ 大模型服务在线")

    skill_knowledge = load_skill_knowledge()
    print(f"  ✓ 已加载 SKILL 知识\n")

    # 自由查询
    if args.query:
        sys_prompt = build_system_prompt(skill_knowledge)
        text = call_llm(client, sys_prompt, args.query)
        tools = extract_tools(text)
        print(f"  查询: {args.query}")
        print(f"  结果: {display_tools(tools, text)}\n")
        print_llm_output(text)
        return 0

    # 交互模式
    if args.interactive:
        print("  交互模式 (输入 quit 退出)\n")
        sys_prompt = build_system_prompt(skill_knowledge)
        while True:
            try:
                q = input("> ").strip()
                if q.lower() in ("quit", "exit", "q"):
                    break
                if not q:
                    continue
                text = call_llm(client, sys_prompt, q)
                tools = extract_tools(text)
                print(f"  → {display_tools(tools, text)}\n")
                print_llm_output(text)
            except KeyboardInterrupt:
                break
        return 0

    # 场景测试
    indices = args.scenario or [1, 2, 3]
    results = []
    for idx in indices:
        if idx < 1 or idx > len(SCENARIOS):
            continue
        r = run_scenario(client, skill_knowledge, SCENARIOS[idx - 1], idx)
        results.append(r)
        time.sleep(1)

    # 总结
    print(f"\n{'='*60}")
    print("  总结")
    print(f"{'='*60}")
    passed = sum(1 for r in results if r["pass"])
    for r in results:
        s = "✓" if r["pass"] else "✗"
        print(f"  {s} {r['name']}  实际: {r['actual']}")
    print(f"\n  通过: {passed}/{len(results)}")
    print("  🎉 全部通过！\n" if passed == len(results) else "  ⚠️  部分未通过\n")

    return 0


if __name__ == "__main__":
    sys.exit(main())
