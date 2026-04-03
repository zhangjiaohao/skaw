"""
MiSKWA 智能路由引擎

实现基于关键词和规则的智能路由系统，提供更高效和可靠的路由决策。
"""

import json
import re
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import asdict
from datetime import datetime

from openai import OpenAI

from .models import (
    ToolDefinition, RoutingResult, KeywordIndex, RoutingRule, MessageType, Message,
    RuntimeSession, RouterConfig
)
from .skill_registry import SkillRegistry
from .runtime import get_runtime, get_session


class KeywordMatcher:
    """关键词匹配器"""

    def __init__(self):
        self.keyword_index: List[KeywordIndex] = []
        self._build_index()

    def _build_index(self):
        """构建关键词索引"""
        registry = SkillRegistry()
        self.keyword_index = []

        for tool in registry.tools:
            # 从工具描述中提取关键词
            keywords = self._extract_keywords(tool.description)
            if keywords:
                self.keyword_index.append(KeywordIndex(
                    tool_name=tool.name,
                    keywords=keywords,
                    weight=1.0
                ))

    def _extract_keywords(self, text: str) -> List[str]:
        """从文本中提取关键词"""
        # 简单的关键词提取逻辑，可以扩展为更复杂的NLP处理
        words = re.findall(r'\b\w+\b', text.lower())
        # 去除停用词和短词
        stop_words = {'the', 'and', 'or', 'in', 'on', 'at', 'to', 'for', 'with', 'by', 'a', 'an', 'is', 'are', 'was', 'were'}
        return [word for word in words if len(word) > 2 and word not in stop_words]

    def match_keywords(self, instruction: str) -> List[Tuple[ToolDefinition, float]]:
        """
        基于关键词匹配工具

        Args:
            instruction: 用户指令

        Returns:
            List[Tuple[ToolDefinition, float]]: 匹配的工具及其置信度
        """
        instruction_words = set(self._extract_keywords(instruction))
        matches = []

        for keyword_index in self.keyword_index:
            # 计算关键词匹配度
            matched_keywords = set(keyword_index.keywords) & instruction_words
            if matched_keywords:
                match_score = len(matched_keywords) / len(keyword_index.keywords)
                # 查找对应的工具定义
                tool = next((t for t in SkillRegistry().tools if t.name == keyword_index.tool_name), None)
                if tool:
                    matches.append((tool, match_score * keyword_index.weight))

        # 按置信度排序
        matches.sort(key=lambda x: x[1], reverse=True)
        return matches


class RuleEngine:
    """路由规则引擎"""

    def __init__(self):
        self.routing_rules: List[RoutingRule] = self._load_rules()

    def _load_rules(self) -> List[RoutingRule]:
        """加载路由规则"""
        # 这里可以从配置文件或数据库加载规则
        # 目前使用硬编码的示例规则
        return [
            RoutingRule(
                name="rf_detr_detection",
                condition="any(word in instruction.lower() for word in ['detect', 'find', 'locate', 'identify'])",
                action="rf_detr_detect_closed_set",
                priority=1
            ),
            RoutingRule(
                name="sam3_segmentation",
                condition="any(word in instruction.lower() for word in ['segment', 'split', 'cut', 'divide'])",
                action="sam3_segment_by_box",
                priority=2
            ),
            RoutingRule(
                name="molmo2_location",
                condition="any(word in instruction.lower() for word in ['locate', 'position', 'coordinate', 'point'])",
                action="molmo2_locate_feature",
                priority=3
            ),
            RoutingRule(
                name="qwen_vqa_understanding",
                condition="any(word in instruction.lower() for word in ['describe', 'explain', 'understand', 'analyze'])",
                action="qwen_vqa_image_understanding",
                priority=4
            )
        ]

    def apply_rules(self, instruction: str, session: Optional[RuntimeSession] = None) -> List[ToolDefinition]:
        """
        应用路由规则

        Args:
            instruction: 用户指令
            session: 运行时会话（可选）

        Returns:
            List[ToolDefinition]: 匹配的工具列表
        """
        matched_tools = []

        for rule in self.routing_rules:
            if not rule.enabled:
                continue

            try:
                # 评估条件
                if eval(rule.condition, {"instruction": instruction, "session": session}):
                    # 查找对应的工具
                    tool = next((t for t in SkillRegistry().tools if t.name == rule.action), None)
                    if tool:
                        matched_tools.append((tool, rule.priority))
            except Exception as e:
                print(f"[ERROR] Rule evaluation failed: {e}")
                continue

        # 按优先级排序
        matched_tools.sort(key=lambda x: x[1])
        return [tool for tool, _ in matched_tools]


class RouteMatcher:
    """路由匹配器"""

    def __init__(self):
        self.keyword_matcher = KeywordMatcher()
        self.rule_engine = RuleEngine()

    def match(self, instruction: str, session: Optional[RuntimeSession] = None) -> RoutingResult:
        """
        执行路由匹配

        Args:
            instruction: 用户指令
            session: 运行时会话（可选）

        Returns:
            RoutingResult: 路由结果
        """
        start_time = datetime.now()

        # 1. 关键词匹配
        keyword_matches = self.keyword_matcher.match_keywords(instruction)
        matched_keywords = [keyword for keyword, _ in keyword_matches]

        # 2. 规则路由
        rule_matches = self.rule_engine.apply_rules(instruction, session)

        # 3. 合并结果
        all_matches = list(set(keyword_matches + [(tool, 0) for tool in rule_matches]))
        all_matches.sort(key=lambda x: x[1], reverse=True)

        # 4. 转换为工具定义列表
        tools = [tool for tool, _ in all_matches]

        # 5. 计算置信度
        confidence = self._calculate_confidence(len(tools), len(keyword_matches), len(rule_matches))

        routing_time = (datetime.now() - start_time).total_seconds()

        return RoutingResult(
            tools=tools,
            matched_keywords=matched_keywords,
            applied_rules=[rule.name for rule in self.rule_engine.routing_rules if rule.enabled],
            confidence=confidence,
            routing_time=routing_time
        )

    def _calculate_confidence(self, total_tools: int, keyword_matches: int, rule_matches: int) -> float:
        """计算路由置信度"""
        if total_tools == 0:
            return 0.0

        # 基于匹配数量的简单置信度计算
        keyword_weight = 0.6
        rule_weight = 0.4

        keyword_score = min(keyword_matches / 5, 1.0) * keyword_weight  # 最多5个关键词匹配
        rule_score = min(rule_matches / 4, 1.0) * rule_weight  # 最多4条规则匹配

        return keyword_score + rule_score


class MiSKWARouter:
    """MiSKWA 智能路由器"""

    def __init__(self, config: Optional[RouterConfig] = None):
        """
        初始化智能路由器

        Args:
            config: 路由器配置
        """
        self.config = config or get_router_config()
        self.client = OpenAI(
            base_url=self.config.api_base,
            api_key=self.config.api_key
        )
        self.matcher = RouteMatcher()
        self.runtime = get_runtime()

    def route(self, user_instruction: str, session_id: Optional[str] = None, verbose: bool = True) -> List[Dict[str, Any]]:
        """
        执行智能路由

        Args:
            user_instruction: 用户的自然语言指令
            session_id: 会话ID（可选）
            verbose: 是否打印详细输出

        Returns:
            List[Dict[str, Any]]: 工具调用列表（OpenAI格式）
        """
        if verbose:
            print("\n" + "="*60)
            print("MiSKWA Router - Intelligent Task Planning")
            print("="*60)
            print(f"\n【用户指令】")
            print(f"{user_instruction}\n")

        # 获取会话上下文
        session = None
        if session_id:
            session = self.runtime.get_session(session_id)
            if session:
                # 添加用户指令到历史
                user_message = Message(role=MessageType.USER, content=user_instruction)
                self.runtime.add_message(session_id, user_message)

        # 执行智能路由
        routing_result = self.matcher.match(user_instruction, session)

        if verbose:
            self._print_routing_result(routing_result)

        # 根据路由模式决定是否使用LLM辅助
        if self.config.routing_mode == "llm" or (self.config.routing_mode == "hybrid" and routing_result.confidence < 0.7):
            return self._llm_routing(routing_result, user_instruction, session)

        # 直接返回路由结果
        return self._format_tools_for_llm(routing_result.tools)

    def _llm_routing(self, routing_result: RoutingResult, instruction: str, session: Optional[RuntimeSession] = None) -> List[Dict[str, Any]]:
        """
        LLM辅助路由

        Args:
            routing_result: 路由结果
            instruction: 用户指令
            session: 运行时会话

        Returns:
            List[Dict[str, Any]]: 工具调用列表
        """
        # 构建系统提示词
        system_prompt = self._build_system_prompt(routing_result)

        # 构建消息
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": instruction}
        ]

        # 如果有会话历史，添加到消息中
        if session and session.history:
            for message in session.history[-5:]:  # 只取最近5条消息
                messages.append({
                    "role": message.role.value,
                    "content": message.content
                })

        try:
            # 调用LLM进行最终确认
            response = self.client.chat.completions.create(
                model=self.config.model,
                messages=messages,
                tools=self._format_tools_for_llm(routing_result.tools),
                tool_choice="auto",
                temperature=self.config.temperature,
                top_p=self.config.top_p,
                max_tokens=self.config.max_tokens
            )

            # 提取工具调用
            tool_calls = response.choices[0].message.tool_calls
            return tool_calls if tool_calls else self._format_tools_for_llm(routing_result.tools)

        except Exception as e:
            if verbose:
                print(f"[ERROR] LLM routing failed: {e}")
            # 回退到路由结果
            return self._format_tools_for_llm(routing_result.tools)

    def _build_system_prompt(self, routing_result: RoutingResult) -> str:
        """构建系统提示词"""
        tool_summary = "\n".join([
            f"- {tool.name}: {tool.description.split(chr(10))[0]}"
            for tool in routing_result.tools[:5]  # 只取前5个工具作为示例
        ])

        matched_keywords = ", ".join(routing_result.matched_keywords) if routing_result.matched_keywords else "无"

        system_prompt = f"""你是 MiSKWA 星载遥感意图路由器，一个专业的遥感图像任务规划系统。

【核心职责】
根据用户的自然语言指令，准确规划并输出工具调用队列（Tool Calls）。
你不需要执行实际的工具调用，只需要规划出最优的工具调用序列。

【智能路由结果】
已通过关键词匹配和规则引擎识别出以下相关工具：
{tool_summary}
（共 {len(routing_result.tools)} 个工具可用）

【匹配关键词】
{matched_keywords}

【应用规则】
{', '.join(routing_result.applied_rules) if routing_result.applied_rules else '无'}

【路由置信度】
{routing_result.confidence:.2%}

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
1. 仅输出 tool_calls，不要添加任何额外的解释性文字，以数组形式显示
2. 每个工具调用必须包含完整的参数
3. 工具调用顺序必须符合逻辑依赖关系
4. 如果后续工具需要前置工具的输出，tool_calls是按照顺序的多个工具名称

【重要提示】
当前为智能路由阶段，系统已通过关键词和规则进行了初步筛选。
"""
        return system_prompt

    def _format_tools_for_llm(self, tools: List[ToolDefinition]) -> List[Dict[str, Any]]:
        """格式化工具为LLM可用的格式"""
        openai_tools = []
        for tool in tools:
            openai_tool = {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.parameters
                }
            }
            openai_tools.append(openai_tool)
        return openai_tools

    def _print_routing_result(self, routing_result: RoutingResult):
        """打印路由结果"""
        print("【智能路由结果】")
        print("-"*60)
        print(f"匹配工具数量: {len(routing_result.tools)}")
        print(f"匹配关键词: {', '.join(routing_result.matched_keywords) if routing_result.matched_keywords else '无'}")
        print(f"应用规则: {', '.join(routing_result.applied_rules) if routing_result.applied_rules else '无'}")
        print(f"路由置信度: {routing_result.confidence:.2%}")
        print(f"路由耗时: {routing_result.routing_time:.3f}秒")

        print("\n【路由匹配的工具】")
        for i, tool in enumerate(routing_result.tools, 1):
            print(f"  {i}. {tool.name}: {tool.description.split(chr(10))[0]}")

        print("\n" + "-"*60)
        print("【注】当前为智能路由阶段，工具尚未执行。")
        print("="*60 + "\n")


def main():
    """测试函数：演示智能路由器的路由规划能力"""
    # 初始化 Router
    router = MiSKWARouter()

    # 打印可用工具
    print("\n【可用工具列表】")
    print("-"*60)
    registry = SkillRegistry()
    for tool_name in registry.get_tool_names():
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