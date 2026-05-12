#!/usr/bin/env python3
"""
MiSKWA 零阶路由验证（Zero-stage Router Verification）

Phase 2: 复合DAG / 动态重规划 / OOM降级 测试
验证 Router 能否根据极简指令规划出复合工具链，并在注入故障后完成动态重规划。

使用方法：
    python zs_router.py                    # 运行全部三个场景
    python zs_router.py --scenario 1       # 只运行场景1（复合DAG）
    python zs_router.py --scenario 2       # 只运行场景2（动态重规划）
    python zs_router.py --scenario 3       # 只运行场景3（OOM降级重规划）
    python zs_router.py --interactive      # 进入交互式模式
    python zs_router.py --help             # 显示帮助信息
"""

import argparse
import json
import sys
import time
from pathlib import Path
from typing import List, Dict, Any, Optional

from openai import OpenAI

# 添加项目根目录到 Python 路径
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from core import MiSKWARouter, SkillRegistry


# ============================================================
# 场景定义
# ============================================================

SCENARIOS = [
    {
        "name": "场景1: 极简指令触发复合DAG（多波次与反复调用）",
        "instruction": "找出基地的有威胁的目标，汇总简报。",
        "description": """
系统需将极简指令解压缩为完整的复合DAG：
1. image_understanding — 分析大图，制定计划，寻找基地
2. detect_closed_set — 闭集模型寻找战机
3. detect_closed_set — 闭集模型寻找车辆
4. detect_closed_set — 闭集模型寻找船只
5. segment_by_point — 联动分割提取轮廓
6. image_understanding — 图像语言大模型汇总威胁简报
""",
        "expected_tools": [
            "image_understanding",
            "detect_closed_set",
            "detect_closed_set",
            "detect_closed_set",
            "segment_by_point",
            "image_understanding",
        ],
        "has_replan": False,
    },
    {
        "name": "场景2: 极简指令触发动态重规划",
        "instruction": "清点基地船只，并预测各船只动向。",
        "description": """
阶段1 (Plan A): 系统初步解压缩与规划
  - image_understanding: 分析大图，制定计划，寻找基地
  - detect_closed_set: 寻找船只
  - segment_by_box: 试图通过框提取轮廓
  - image_understanding: 图像语言大模型分析检测结果

阶段2: 注入底层物理模型报错
  - 在 detect_closed_set 执行后注入报错信息

阶段3 (Plan B): 系统应急重规划
  - locate_feature: 调用molmo2模型定位船只尾迹
  - segment_by_point: 进行像素轮廓提取
  - image_understanding: 结合船只检测与尾迹检测结果，输出预测
""",
        "expected_tools_plan_a": [
            "image_understanding",
            "detect_closed_set",
            "segment_by_box",
            "image_understanding",
        ],
        "mock_error_injection": {
            "trigger_on_tool": "detect_closed_set",
            "rethink_message": (
                "ExecutionFailed: 检测到船只目标，但是由于闭集目标检测算法"
                "无法检测船只尾迹，需要重新规划调度方案。"
            ),
        },
        "expected_tools_plan_b": [
            "locate_feature",
            "segment_by_point",
            "image_understanding",
        ],
        "has_replan": True,
    },
    {
        "name": "场景3: 资源突发抢占(OOM)引发的动态降级与重规划",
        "instruction": "找出基地有威胁的目标，并生成简报。",
        "description": """
阶段1 (Plan A): 系统的初步解压缩与全量规划
  - image_understanding: 分析大图，制定计划，寻找基地
  - detect_closed_set: 闭集模型寻找战机
  - detect_closed_set: 闭集模型寻找车辆
  - detect_closed_set: 闭集模型寻找船只
  - segment_by_point: 联动分割提取轮廓
  - image_understanding: 图像语言大模型汇总威胁简报

阶段2: 环境级故障注入 (VRAM OOM)
  - 在 segment_by_point 执行时注入 OOM 报错

阶段3 (Plan B - Graceful Degradation): 系统降级重规划
  - detect_closed_set: 闭集模型寻找飞机
  - detect_closed_set: 闭集模型寻找车辆
  - detect_closed_set: 闭集模型寻找船只
  - image_understanding: 图像语言大模型汇总威胁简报
""",
        "expected_tools_plan_a": [
            "image_understanding",
            "detect_closed_set",
            "detect_closed_set",
            "detect_closed_set",
            "segment_by_point",
            "image_understanding",
        ],
        "mock_error_injection": {
            "trigger_on_tool": "segment_by_point",
            "error_message": (
                "OutOfMemoryError (OOM): 显存分配失败！星载通信加密子系统突发启动，"
                "强行抢占了 8GB 显存。系统建议：降级为输出点位坐标，并重新加载闭集模型。"
            ),
        },
        "expected_tools_plan_b": [
            "detect_closed_set",
            "detect_closed_set",
            "detect_closed_set",
            "image_understanding",
        ],
        "has_replan": True,
    },
]


def print_banner():
    """打印欢迎横幅"""
    banner = """
╔══════════════════════════════════════════════════════════════════╗
║                                                                  ║
║           MiSKWA - 星载遥感微智能体系统                          ║
║           Phase 2: 复合DAG / 动态重规划 / OOM降级 验证           ║
║                                                                  ║
╚══════════════════════════════════════════════════════════════════╝
"""
    print(banner)


def extract_tool_names(tool_calls) -> List[str]:
    """从 tool_calls 结果中提取工具名称列表"""
    if not tool_calls:
        return []

    names = []
    for tc in tool_calls:
        if hasattr(tc, "function"):
            # OpenAI ChatCompletionMessageToolCall 对象
            names.append(tc.function.name)
        elif isinstance(tc, dict):
            # 字典格式 —— 可能是 _format_tools_for_llm 返回的工具定义格式
            func = tc.get("function", {})
            if isinstance(func, dict):
                names.append(func.get("name", ""))
            else:
                names.append(func.name if hasattr(func, "name") else str(func))
    return names


def llm_replan(
    client: OpenAI,
    model: str,
    original_instruction: str,
    plan_a_tools: List[str],
    error_info: Dict[str, Any],
    all_tools_defs: List[Dict[str, Any]],
) -> List[str]:
    """
    使用 LLM 进行动态重规划

    将 Plan A 的结果 + 错误注入信息发送给 LLM，让其自主生成 Plan B。

    Args:
        client: OpenAI 客户端
        model: 模型名称
        original_instruction: 原始用户指令
        plan_a_tools: Plan A 规划的工具序列
        error_info: 错误注入信息 dict (trigger_on_tool, rethink_message/error_message)
        all_tools_defs: 所有可用工具的 OpenAI 格式定义

    Returns:
        Plan B 的工具名称列表
    """
    trigger_tool = error_info.get("trigger_on_tool", "")
    error_msg = error_info.get("rethink_message") or error_info.get("error_message", "")

    system_prompt = f"""你是 MiSKWA 星载遥感意图路由器，负责动态任务重规划。

【核心职责】
原始用户指令为：{original_instruction}

系统已执行了 Plan A 的工具调用序列：
{json.dumps(plan_a_tools, ensure_ascii=False)}

但在执行工具 "{trigger_tool}" 时，发生了以下错误：
{error_msg}

你需要根据错误信息，重新规划一个 Plan B 工具调用序列来完成任务。
Plan B 必须避开导致错误的能力域，并使用替代工具完成相同目标。

【工具选择原则】
1. 标准类别检测（船只、飞机、车辆等）：使用 detect_closed_set
2. 长尾特征定位（尾迹位置、运动状态等）：使用 locate_feature
3. 像素级分割：使用 segment_by_point 或 segment_by_box
4. 开放世界检测：使用 open_world_detect
5. 全局场景理解/综合分析：使用 image_understanding

【输出要求】
1. 必须返回 tool_calls，每个调用包含完整的参数
2. 工具调用顺序必须符合逻辑依赖关系
3. Plan B 必须能绕过失败的工具，用替代方案完成任务
"""

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"原始指令：{original_instruction}\n请重新规划任务。"},
    ]

    try:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            tools=all_tools_defs,
            temperature=0.1,
            top_p=0.8,
            max_tokens=2048,
        )

        tool_calls = response.choices[0].message.tool_calls
        if tool_calls:
            return [tc.function.name for tc in tool_calls]
        else:
            # 如果没有 tool_calls，提取文本响应
            content = response.choices[0].message.content
            print(f"[WARNING] LLM 未返回 tool_calls，响应内容：{content[:200]}")
            return []

    except Exception as e:
        print(f"[ERROR] LLM 重规划失败: {e}")
        return []


def run_scenario(
    router: MiSKWARouter,
    client: OpenAI,
    model: str,
    all_tools_defs: List[Dict[str, Any]],
    scenario: Dict[str, Any],
    scenario_idx: int,
) -> Dict[str, Any]:
    """
    运行单个测试场景

    Args:
        router: MiSKWARouter 实例
        client: OpenAI 客户端
        model: 模型名称
        all_tools_defs: 所有可用工具定义
        scenario: 场景定义 dict
        scenario_idx: 场景编号

    Returns:
        测试结果 dict
    """
    result = {"name": scenario["name"], "plan_a_pass": False, "plan_b_pass": False}

    print(f"\n{'█'*70}")
    print(f"场景 {scenario_idx}: {scenario['name']}")
    print(f"{'█'*70}\n")
    print(f"【用户指令】 {scenario['instruction']}")
    print(f"【场景描述】 {scenario['description']}")

    # ========================================
    # 阶段 1: Plan A — 初步路由规划
    # ========================================
    print(f"\n{'━'*70}")
    print("阶段 1: Plan A — 初步路由规划")
    print(f"{'━'*70}\n")

    expected_plan_a = scenario.get("expected_tools") or scenario.get("expected_tools_plan_a")
    print(f"【预期 Plan A 工具序列】 {expected_plan_a}")

    try:
        tool_calls = router.route(scenario["instruction"], verbose=True)
        actual_plan_a = extract_tool_names(tool_calls)
    except Exception as e:
        print(f"[ERROR] Plan A 路由失败: {e}")
        actual_plan_a = []

    print(f"\n【实际 Plan A 工具序列】 {actual_plan_a}")

    # 验证 Plan A：检查预期工具是否都出现在实际结果中（允许顺序差异）
    # 对于复合 DAG，某些工具可能出现多次（如 detect_closed_set, image_understanding）
    # 验证策略：将预期和实际都转为"带重复计数"的比较
    plan_a_pass = _compare_tool_sequence(expected_plan_a, actual_plan_a)
    result["plan_a_pass"] = plan_a_pass
    result["actual_plan_a"] = actual_plan_a

    if plan_a_pass:
        print(f"\n【验证结果】 ✓ Plan A 通过")
    else:
        print(f"\n【验证结果】 ✗ Plan A 未通过")
        print(f"  预期: {expected_plan_a}")
        print(f"  实际: {actual_plan_a}")

    # ========================================
    # 阶段 2 & 3: 动态重规划（仅对场景2、3）
    # ========================================
    if scenario["has_replan"]:
        error_info = scenario["mock_error_injection"]
        expected_plan_b = scenario["expected_tools_plan_b"]

        print(f"\n{'━'*70}")
        print("阶段 2: 注入故障")
        print(f"{'━'*70}\n")

        trigger_tool = error_info["trigger_on_tool"]
        error_msg = error_info.get("rethink_message") or error_info.get("error_message", "")
        print(f"【故障注入点】 工具: {trigger_tool}")
        print(f"【故障信息】 {error_msg}")

        print(f"\n{'━'*70}")
        print("阶段 3: Plan B — 动态重规划")
        print(f"{'━'*70}\n")

        print(f"【预期 Plan B 工具序列】 {expected_plan_b}")

        # 使用 LLM 进行重规划
        actual_plan_b = llm_replan(
            client=client,
            model=model,
            original_instruction=scenario["instruction"],
            plan_a_tools=actual_plan_a,
            error_info=error_info,
            all_tools_defs=all_tools_defs,
        )

        print(f"\n【实际 Plan B 工具序列】 {actual_plan_b}")

        # 验证 Plan B
        plan_b_pass = _compare_tool_sequence(expected_plan_b, actual_plan_b)
        result["plan_b_pass"] = plan_b_pass
        result["actual_plan_b"] = actual_plan_b

        if plan_b_pass:
            print(f"\n【验证结果】 ✓ Plan B 通过")
        else:
            print(f"\n【验证结果】 ✗ Plan B 未通过")
            print(f"  预期: {expected_plan_b}")
            print(f"  实际: {actual_plan_b}")

    return result


def _compare_tool_sequence(expected: List[str], actual: List[str]) -> bool:
    """
    比较两个工具序列是否匹配

    策略：
    - 检查 expected 中的每个工具是否在 actual 中出现（允许顺序差异）
    - 对于重复出现的工具（如 detect_closed_set 出现3次），检查实际出现次数是否 >= 预期次数
    - 额外的工具不视为错误（LLM 可能规划了更多步骤）

    Args:
        expected: 预期工具序列
        actual: 实际工具序列

    Returns:
        是否通过验证
    """
    # 统计预期中每个工具的出现次数
    expected_counts = {}
    for tool in expected:
        expected_counts[tool] = expected_counts.get(tool, 0) + 1

    # 统计实际中每个工具的出现次数
    actual_counts = {}
    for tool in actual:
        actual_counts[tool] = actual_counts.get(tool, 0) + 1

    # 检查每个预期工具是否满足出现次数要求
    for tool, count in expected_counts.items():
        actual_count = actual_counts.get(tool, 0)
        if actual_count < count:
            return False

    # 检查实际结果中是否有不在预期中的工具（宽松检查：只允许 image_understanding 多出）
    # 因为 LLM 可能会额外调用 image_understanding 进行场景理解
    allowed_extra = {"image_understanding"}
    for tool in actual_counts:
        if tool not in expected_counts and tool not in allowed_extra:
            return False

    return True


def run_all_scenarios(
    router: MiSKWARouter,
    client: OpenAI,
    model: str,
    all_tools_defs: List[Dict[str, Any]],
    scenario_indices: Optional[List[int]] = None,
):
    """
    运行全部（或指定）场景

    Args:
        router: MiSKWARouter 实例
        client: OpenAI 客户端
        model: 模型名称
        all_tools_defs: 所有可用工具定义
        scenario_indices: 要运行的场景编号列表（1-based），None 表示全部
    """
    if scenario_indices is None:
        scenario_indices = list(range(1, len(SCENARIOS) + 1))

    results = []
    for idx in scenario_indices:
        if idx < 1 or idx > len(SCENARIOS):
            print(f"[ERROR] 场景编号 {idx} 不存在，跳过")
            continue

        scenario = SCENARIOS[idx - 1]
        result = run_scenario(router, client, model, all_tools_defs, scenario, idx)
        results.append(result)
        time.sleep(1)  # 间隔1秒避免请求过快

    # ========================================
    # 测试总结
    # ========================================
    print(f"\n{'='*70}")
    print("测试总结")
    print(f"{'='*70}\n")

    total = len(results)
    plan_a_passed = sum(1 for r in results if r["plan_a_pass"])
    plan_b_passed = sum(1 for r in results if r.get("plan_b_pass", True))  # 无replan的场景默认通过

    for r in results:
        plan_a_status = "✓ 通过" if r["plan_a_pass"] else "✗ 未通过"
        plan_b_status = "✓ 通过" if r.get("plan_b_pass", True) else "✗ 未通过"
        has_replan = "有重规划" if r.get("plan_b_pass") is not None else "无重规划"
        print(f"  {r['name']}: Plan A {plan_a_status} | Plan B {plan_b_status} ({has_replan})")

    print(f"\nPlan A 通过: {plan_a_passed}/{total}")
    print(f"Plan B 通过: {plan_b_passed}/{total}")

    all_passed = plan_a_passed == total and plan_b_passed == total
    if all_passed:
        print("\n🎉 所有场景通过！")
    else:
        print("\n⚠️  部分场景未通过，请检查路由与重规划逻辑。")

    print(f"{'='*70}\n")


def run_interactive_mode(router: MiSKWARouter, client: OpenAI, model: str, all_tools_defs: List[Dict[str, Any]]):
    """
    运行交互式模式

    Args:
        router: MiSKWARouter 实例
        client: OpenAI 客户端
        model: 模型名称
        all_tools_defs: 所有可用工具定义
    """
    print("\n" + "="*70)
    print("进入交互式模式 — 复合DAG / 动态重规划 验证")
    print("="*70 + "\n")

    print("输入自然语言指令，Router 将规划工具调用序列。")
    print("输入 'replan' 可模拟故障注入并触发重规划。")
    print("输入 'quit' 或 'exit' 退出交互模式。\n")

    print("【可用工具列表】")
    print("-"*70)
    registry = SkillRegistry()
    for tool_name in registry.get_tool_names():
        print(f"  - {tool_name}")
    print("-"*70 + "\n")

    while True:
        try:
            user_input = input("\n> ").strip()

            if not user_input:
                continue

            if user_input.lower() in ['quit', 'exit', 'q']:
                print("\n退出交互模式。")
                break

            if user_input.lower() == 'replan':
                # 交互式重规划测试
                instruction = input("输入原始指令: ").strip()
                if not instruction:
                    continue

                trigger_tool = input("注入故障的工具名称 (如 segment_by_point): ").strip()
                error_msg = input("故障信息: ").strip()

                if not trigger_tool or not error_msg:
                    continue

                print(f"\n{'━'*70}")
                print("阶段 1: 初步路由规划")
                print(f"{'━'*70}\n")

                tool_calls = router.route(instruction, verbose=True)
                plan_a_tools = extract_tool_names(tool_calls)
                print(f"\n【Plan A 工具序列】 {plan_a_tools}")

                print(f"\n{'━'*70}")
                print("阶段 2: 注入故障 → 阶段 3: 重规划")
                print(f"{'━'*70}\n")

                plan_b_tools = llm_replan(
                    client=client,
                    model=model,
                    original_instruction=instruction,
                    plan_a_tools=plan_a_tools,
                    error_info={"trigger_on_tool": trigger_tool, "rethink_message": error_msg},
                    all_tools_defs=all_tools_defs,
                )
                print(f"\n【Plan B 工具序列】 {plan_b_tools}")
                continue

            # 普通路由测试
            print()
            router.route(user_input, verbose=True)

        except KeyboardInterrupt:
            print("\n\n检测到中断，退出交互模式。")
            break
        except Exception as e:
            print(f"\n[ERROR] {e}")


def main():
    """主函数"""
    parser = argparse.ArgumentParser(
        description="MiSKWA 零阶路由验证 — 复合DAG / 动态重规划 / OOM降级",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例：
  python zs_router.py                    运行全部三个场景
  python zs_router.py --scenario 1       只运行场景1（复合DAG）
  python zs_router.py --scenario 2       只运行场景2（动态重规划）
  python zs_router.py --scenario 3       只运行场景3（OOM降级重规划）
  python zs_router.py --interactive      进入交互式模式
  python zs_router.py --list-tools       列出所有可用工具
        """
    )

    parser.add_argument(
        '-s', '--scenario',
        type=int,
        nargs='+',
        help='指定要运行的场景编号 (1-3)'
    )

    parser.add_argument(
        '-i', '--interactive',
        action='store_true',
        help='进入交互式模式'
    )

    parser.add_argument(
        '-l', '--list-tools',
        action='store_true',
        help='列出所有可用工具'
    )

    parser.add_argument(
        '-q', '--query',
        type=str,
        help='直接查询并打印路由结果'
    )

    args = parser.parse_args()

    print_banner()

    # 初始化 Router 和 OpenAI 客户端
    try:
        router = MiSKWARouter()
    except Exception as e:
        print(f"[ERROR] 初始化 Router 失败: {e}")
        print("\n请确保：")
        print("1. llama-server 正在运行（http://127.0.0.1:8000/v1）")
        print("2. miskwa/skills/ 目录下存在有效的 SKILL.md 文件")
        return 1

    # 获取 OpenAI 客户端和模型名称（从 router 的配置中读取）
    client = router.client
    model = router.config.model

    # 加载所有工具定义（用于重规划时传给 LLM）
    registry = SkillRegistry()
    all_tools_defs = registry.get_openai_tools()

    # 处理不同的运行模式
    if args.list_tools:
        print("\n【可用工具列表】")
        print("-"*70)
        for tool_name in registry.get_tool_names():
            tool_def = registry.get_tool_by_name(tool_name)
            print(f"\n  工具名称: {tool_name}")
            print(f"  所属技能: {tool_def.skill_name}")
            desc_preview = tool_def.description.split('\n')[0][:80]
            print(f"  描述: {desc_preview}...")
        print("-"*70)

    elif args.query:
        print(f"\n【查询】{args.query}\n")
        router.route(args.query, verbose=True)

    elif args.interactive:
        run_interactive_mode(router, client, model, all_tools_defs)

    else:
        # 默认：运行场景测试
        scenario_indices = args.scenario if args.scenario else None
        run_all_scenarios(router, client, model, all_tools_defs, scenario_indices)

    return 0


if __name__ == "__main__":
    sys.exit(main())