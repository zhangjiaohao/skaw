#!/usr/bin/env python3
"""
MiSKWA Router 测试入口

Phase 1 纯文本路由验证阶段：
测试 Router 能否根据自然语言指令，准确规划出工具调用链（Tool Calls）。

使用方法：
    python test_router.py                    # 运行预设测试用例
    python test_router.py --interactive      # 进入交互式模式
    python test_router.py --help            # 显示帮助信息
"""

import argparse
import sys
from pathlib import Path

# 添加项目根目录到 Python 路径
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from core import MiSKWARouter


def print_banner():
    """打印欢迎横幅"""
    banner = """
╔══════════════════════════════════════════════════════════════════╗
║                                                                  ║
║           MiSKWA - 星载遥感微智能体系统                          ║
║           Phase 1: 纯文本路由与任务规划验证                      ║
║                                                                  ║
╚══════════════════════════════════════════════════════════════════╝
"""
    print(banner)


def run_predefined_tests(router):
    """
    运行预定义的测试用例

    Args:
        router: MiSKWARouter 实例
    """
    test_cases = [
        {
            "name": "标准类别检测",
            "instruction": "统计图片中的船只数量",
            "expected_tools": ["detect_closed_set"]
        },
        {
            "name": "联动规划（定位+分割）",
            "instruction": "把船只尾迹找出来并高亮",
            "expected_tools": ["locate_feature", "segment_by_point"]
        },
        {
            "name": "检测+分割联动",
            "instruction": "检测所有的飞机并分割出来",
            "expected_tools": ["detect_closed_set", "segment_by_box"]
        },
        {
            "name": "全局场景理解",
            "instruction": "描述这张图的场景",
            "expected_tools": ["image_understanding"]
        },
        {
            "name": "长尾特征定位",
            "instruction": "找出被炸毁的仓库的一角",
            "expected_tools": ["locate_feature"]
        },
        {
            "name": "开放世界检测",
            "instruction": "找出所有的船只尾迹",
            "expected_tools": ["open_world_detect"]
        },
        {
            "name": "检测+分割联动",
            "instruction": "分割图中正在运动的船只",
            "expected_tools": ["detect_closed_set", "segment_by_box"]
        },
        {
            "name": "检测",
            "instruction": "检测图中的机场和跑道",
            "expected_tools": ["detect_closed_set", "segment_by_box"]
        },
        {
            "name": "联动规划（定位+分割）",
            "instruction": "图中哪些船只是运动状态？请高亮显示",
            "expected_tools": ["locate_feature", "segment_by_point"]
        },
        {
            "name": "全局场景理解",
            "instruction": "用自然语言描述图像的整体场景信息",
            "expected_tools": ["image_understanding"]
        },
        {
            "name": "检测",
            "instruction": "找出停靠在岸边静止的船只",
            "expected_tools": ["detect_closed_set"]
        }
    ]
    # "描述图中运动船只的位置",
    # "图中哪些船只是运动状态？请高亮显示",
    # "请描述图像中具有威胁的船只有哪些",
    # "分割图中正在运动的船只",
    # "检测可疑的船只并分割",
    # "检测图中的机场和跑道",
    # "找出停靠在岸边静止的船只",
    # "用自然语言描述图像的整体场景信息",
    # "检测图中运动的船只并输出各自的经纬度坐标"

    print("\n" + "="*60)
    print(f"开始运行 {len(test_cases)} 个预定义测试用例")
    print("="*60 + "\n")

    results = []

    for i, test_case in enumerate(test_cases, 1):
        print(f"\n{'█'*60}")
        print(f"测试用例 {i}/{len(test_cases)}: {test_case['name']}")
        print(f"指令: {test_case['instruction']}")
        print(f"预期工具: {', '.join(test_case['expected_tools'])}")
        print(f"{'█'*60}\n")

        try:
            tool_calls = router.route(test_case['instruction'], verbose=True)

            # 提取实际使用的工具
            # tool_calls 可能是字典列表或 OpenAI ChatCompletionMessageToolCall 对象列表
            if tool_calls:
                actual_tools = []
                for tc in tool_calls:
                    if hasattr(tc, 'function'):
                        # OpenAI ChatCompletionMessageToolCall 对象
                        actual_tools.append(tc.function.name)
                    elif isinstance(tc, dict):
                        # 字典格式
                        actual_tools.append(tc.get("function", {}).get("name"))
            else:
                actual_tools = []

            # 简单验证
            if set(actual_tools) == set(test_case['expected_tools']):
                status = "✓ 通过"
                results.append(True)
            else:
                status = "✗ 未通过"
                results.append(False)

            print(f"\n【验证结果】{status}")
            print(f"预期: {test_case['expected_tools']}")
            print(f"实际: {actual_tools}")

        except Exception as e:
            print(f"\n[ERROR] 测试失败: {e}")
            results.append(False)

        if i < len(test_cases):
            print("\n" + "█"*60 + "\n")

    # 打印测试总结
    print("\n" + "="*60)
    print("测试总结")
    print("="*60)
    passed = sum(results)
    total = len(results)
    print(f"\n通过: {passed}/{total}")
    print(f"失败: {total - passed}/{total}")

    if passed == total:
        print("\n🎉 所有测试用例通过！")
    else:
        print("\n⚠️  部分测试用例未通过，请检查路由逻辑。")

    print("="*60 + "\n")


def run_interactive_mode(router):
    """
    运行交互式模式

    Args:
        router: MiSKWARouter 实例
    """
    print("\n" + "="*60)
    print("进入交互式模式")
    print("="*60 + "\n")

    print("输入自然语言指令，Router 将规划工具调用序列。")
    print("输入 'quit' 或 'exit' 退出交互模式。\n")

    print("【可用工具列表】")
    print("-"*60)
    for tool_name in router.list_available_tools():
        print(f"  - {tool_name}")
    print("-"*60 + "\n")

    while True:
        try:
            user_input = input("\n> ").strip()

            if not user_input:
                continue

            if user_input.lower() in ['quit', 'exit', 'q']:
                print("\n退出交互模式。")
                break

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
        description="MiSKWA Router 测试工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例：
  python test_router.py                    运行预设测试用例
  python test_router.py --interactive      进入交互式模式
  python test_router.py --list-tools       列出所有可用工具
        """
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

    # 初始化 Router
    try:
        router = MiSKWARouter()
    except Exception as e:
        print(f"[ERROR] 初始化 Router 失败: {e}")
        print("\n请确保：")
        print("1. Qwen3.5-27B 模型服务正在运行（http://127.0.0.1:8000/v1）")
        print("2. miskwa/skills/ 目录下存在有效的 SKILL.md 文件")
        return 1

    # 处理不同的运行模式
    if args.list_tools:
        print("\n【可用工具列表】")
        print("-"*60)
        for tool_name in router.list_available_tools():
            tool_def = router.get_tool_definition(tool_name)
            print(f"\n工具名称: {tool_name}")
            print(f"所属技能: {tool_def.skill_name}")
            desc_preview = tool_def.description.split('\n')[0][:80]
            print(f"描述: {desc_preview}...")
        print("-"*60)

    elif args.query:
        print(f"\n【查询】{args.query}\n")
        router.route(args.query, verbose=True)

    elif args.interactive:
        run_interactive_mode(router)

    else:
        # 默认：运行预设测试用例
        run_predefined_tests(router)

    return 0


if __name__ == "__main__":
    sys.exit(main())
