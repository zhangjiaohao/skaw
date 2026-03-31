"""
MiSKWA Router - 星载遥感意图路由器

[Innovation 3] 类 OpenClaw 任务调度：
大模型仅做意图判断和 DAG（有向无环图）生成，
具体的 API 调用通过车道队列（Lane Queue）严格串行执行。

当前阶段（Phase 1）：
- 仅进行纯文本路由与任务规划验证
- Router 根据用户自然语言指令，规划工具调用链（Tool Calls）
- 不执行实际的工具调用和模型推理
"""

import json
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from openai import OpenAI

from .skill_registry import SkillRegistry, ToolDefinition


@dataclass
class RouterConfig:
    """Router 配置"""
    model: str = "qwen3.5-27b"
    api_base: str = "http://127.0.0.1:8000/v1"
    api_key: str = "sk-no-key-required"
    temperature: float = 0.1
    top_p: float = 0.8
    max_tokens: int = 2048


class MiSKWARouter:
    """
    MiSKWA 主脑路由器

    职责：
    1. 初始化 OpenAI 客户端，连接本地 Qwen3.5-27B 模型
    2. 从 skill_registry 加载动态工具列表
    3. 接收用户自然语言指令
    4. 调用 LLM 进行意图理解与 DAG 生成
    5. 输出 Tool Calls 序列（仅规划，不执行）
    """

    def __init__(self, config: RouterConfig = None, skills_dir: str = None):
        """
        初始化 Router

        Args:
            config: Router 配置，默认使用预设配置
            skills_dir: 技能目录路径，默认自动查找
        """
        self.config = config or RouterConfig()
        self.client = OpenAI(
            base_url=self.config.api_base,
            api_key=self.config.api_key
        )

        # [Innovation 2] 从技能目录加载工具注册表
        self.registry = SkillRegistry(skills_dir=skills_dir)
        self.dynamic_tools = self.registry.get_openai_tools()

        print(f"[INFO] MiSKWA Router initialized")
        print(f"[INFO] Model: {self.config.model}")
        print(f"[INFO] API Base: {self.config.api_base}")
        print(f"[INFO] Loaded {len(self.dynamic_tools)} tools")

    def _build_system_prompt(self) -> str:
        """
        构建系统提示词

        Returns:
            系统提示词字符串
        """
        # 从工具定义中提取关键信息，增强系统提示词
        tool_summary = "\n".join([
            f"- {tool['function']['name']}: {tool['function']['description'].split(chr(10))[0]}"
            for tool in self.dynamic_tools[:5]  # 只取前 5 个工具作为示例
        ])

        system_prompt = f"""你是 MiSKWA 星载遥感意图路由器，一个专业的遥感图像任务规划系统。

【核心职责】
根据用户的自然语言指令，准确规划并输出工具调用队列（Tool Calls）。
你不需要执行实际的工具调用，只需要规划出最优的工具调用序列。

【可用工具概览】
{tool_summary}
（共 {len(self.dynamic_tools)} 个工具可用）

【工具选择原则】
1. 优先使用 rf_detr 的标准类别检测（速度快、显存占用小）
2. 当目标不在标准类别中时，使用 sam3_segmenter 的开放世界检测
3. 需要精确定位长尾特征时，使用 molmo2_locator
4. 需要分割时，根据输入类型选择 sam3 的点提示或框提示工具
5. 需要全局场景理解时，使用 qwen_vqa 的图像理解能力

【联动规划示例】
- 用户："把船只尾迹找出来并高亮"
  → 先用 molmo2_locator 获取坐标点，再用 sam3_segmenter 的点提示工具进行分割
- 用户："检测所有的飞机并分割出来"
  → 先用 rf_detr 检测飞机，再用 sam3_segmenter 的框提示工具进行分割

【输出要求】
1. 仅输出 tool_calls，不要添加任何额外的解释性文字，以数组形式显示，若为多个值以逗号分隔
2. 每个工具调用必须包含完整的参数
3. 工具调用顺序必须符合逻辑依赖关系
4. 如果后续工具需要前置工具的输出，tool_calls是按照顺序的多个工具名称

【重要提示】
当前为 Phase 1 纯文本验证阶段，你只需要规划工具调用序列，不需要考虑实际的图像处理。
"""
# 4. 如果后续工具需要前置工具的输出，tool_calls是按照顺序的多个工具名称

# 1. 仅输出 tool_calls，不要添加任何额外的解释性文字，以数组形式显示，若为多个值以逗号分隔
# 4. 如果后续工具需要前置工具的输出，使用引用格式（如 "from:step_1_output"）
        return system_prompt

    def route(self, user_instruction: str, verbose: bool = True) -> List[Dict[str, Any]]:
        """
        执行路由规划

        Args:
            user_instruction: 用户的自然语言指令
            verbose: 是否打印详细输出

        Returns:
            工具调用列表（OpenAI 格式）
        """
        if verbose:
            print("\n" + "="*60)
            print("MiSKWA Router - Task Planning")
            print("="*60)
            print(f"\n【用户指令】")
            print(f"{user_instruction}\n")

        # 构建 OpenAI API 请求
        messages = [
            {"role": "system", "content": self._build_system_prompt()},
            {"role": "user", "content": user_instruction}
        ]

        try:
            # 调用 LLM 进行任务规划
            response = self.client.chat.completions.create(
                model=self.config.model,
                messages=messages,
                tools=self.dynamic_tools,
                tool_choice="auto",
                temperature=self.config.temperature,
                top_p=self.config.top_p,
                max_tokens=self.config.max_tokens
            )
            print(response.choices)
            # 提取工具调用
            tool_calls = response.choices[0].message.tool_calls
            print(tool_calls)
            
            if verbose:
                self._print_routing_result(tool_calls)

            return tool_calls

        except Exception as e:
            if verbose:
                print(f"[ERROR] Router planning failed: {e}")
            raise

    def _print_routing_result(self, tool_calls: List[Dict[str, Any]]):
        """
        打印路由结果

        Args:
            tool_calls: 工具调用列表
        """
        print("【Router 规划的 Tool Calls】")
        print("-"*60)
        print(tool_calls)
        if not tool_calls:
            print("（无工具调用）")
        else:
            for i, tool_call in enumerate(tool_calls, 1):
                print(f"\nStep {i}:")
                print(f"  Tool: {tool_call.function.name}")
                print(f"  Arguments:")
                try:
                    args = json.loads(tool_call.function.arguments)
                    for key, value in args.items():
                        print(f"    {key}: {value}")
                except json.JSONDecodeError:
                    print(f"    {tool_call.function.arguments}")

        print("\n" + "-"*60)
        print("【注】当前为 Phase 1 纯文本验证，工具尚未执行。")
        print("="*60 + "\n")

    def get_tool_definition(self, tool_name: str) -> ToolDefinition:
        """
        获取工具定义

        Args:
            tool_name: 工具名称

        Returns:
            ToolDefinition 对象
        """
        return self.registry.get_tool_by_name(tool_name)

    def list_available_tools(self) -> List[str]:
        """
        列出所有可用工具

        Returns:
            工具名称列表
        """
        return self.registry.get_tool_names()


def main():
    """测试函数：演示 Router 的路由规划能力"""
    # 初始化 Router
    router = MiSKWARouter()

    # 打印可用工具
    print("\n【可用工具列表】")
    print("-"*60)
    for tool_name in router.list_available_tools():
        print(f"  - {tool_name}")
    print("-"*60 + "\n")

    # 测试用例
    test_cases = [
        "统计图片中的船只数量",
        "把船只尾迹找出来并高亮",
        "检测所有的飞机并分割出来",
        "描述这张图的场景",
        "找出被炸毁的仓库的一角",
        "分割这片区域的植被",
        
        "描述图中运动船只的位置",
        "图中哪些船只是运动状态？请高亮显示",
        "请描述图像中具有威胁的船只有哪些",
        "分割图中正在运动的船只",
        "检测可疑的船只并分割",
        "检测图中的机场和跑道",
        "找出停靠在岸边静止的船只",
        "用自然语言描述图像的整体场景信息",
        "检测图中运动的船只并输出各自的经纬度坐标"
    ]

    print("\n【开始测试】")
    print("="*60 + "\n")

    for i, test_instruction in enumerate(test_cases, 1):
        print(f"\n测试用例 {i}/{len(test_cases)}: {test_instruction}")
        router.route(test_instruction, verbose=True)

        # 添加分隔符
        if i < len(test_cases):
            print("\n" + "█"*60 + "\n")


if __name__ == "__main__":
    main()
