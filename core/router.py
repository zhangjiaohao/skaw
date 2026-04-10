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

try:
    import jieba
    import jieba.analyse
    JIEBA_AVAILABLE = True
except ImportError:
    JIEBA_AVAILABLE = False
    print("[WARNING] jieba not installed, Chinese keyword extraction will be limited")

from .models import (
    ToolDefinition, RoutingResult, KeywordIndex, RoutingRule, MessageType, Message,
    RuntimeSession, RouterConfig
)
from .skill_registry import SkillRegistry
from .runtime import get_runtime, get_session
from .config import get_router_config


class KeywordMatcher:
    """关键词匹配器"""

    _registry = None  # 类级别的共享注册表

    def __init__(self):
        self.keyword_index: List[KeywordIndex] = []
        self._build_index()

    @classmethod
    def get_registry(cls):
        """获取共享的注册表实例"""
        if cls._registry is None:
            cls._registry = SkillRegistry()
        return cls._registry

    def _build_index(self):
        """构建关键词索引"""
        registry = self.get_registry()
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
        """从文本中提取关键词（支持中英文）"""
        keywords = []

        # 中文停用词
        chinese_stop_words = {'的', '是', '在', '有', '和', '了', '与', '对', '这', '那', '个', '中', '为',
                              '以', '及', '等', '到', '从', '被', '把', '将', '能', '会', '可以', '需要',
                              '要', '请', '用', '这', '那', '此', '该', '其', '它', '他', '她', '们',
                              '什么', '怎么', '如何', '哪', '哪些', '多少', '几', '是否', '不要', '不'}

        english_stop_words = {'the', 'and', 'or', 'in', 'on', 'at', 'to', 'for', 'with', 'by',
                              'a', 'an', 'is', 'are', 'was', 'were', 'be', 'been', 'being',
                              'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would',
                              'could', 'should', 'may', 'might', 'must', 'shall', 'can',
                              'this', 'that', 'these', 'those', 'it', 'its', 'of', 'as'}

        if JIEBA_AVAILABLE:
            # 使用jieba提取中文关键词
            chinese_keywords = jieba.analyse.extract_tags(text, topK=20, withWeight=False)
            keywords.extend([k for k in chinese_keywords if k not in chinese_stop_words])

        # 提取英文关键词
        english_words = re.findall(r'\b[a-zA-Z]+\b', text.lower())
        keywords.extend([w for w in english_words if len(w) > 2 and w not in english_stop_words])

        # 提取中文关键词（简单分词作为备选）
        if not JIEBA_AVAILABLE:
            # 简单的中文词语提取（2-4字的词）
            chinese_chars = re.findall(r'[\u4e00-\u9fff]+', text)
            for phrase in chinese_chars:
                if 2 <= len(phrase) <= 4 and phrase not in chinese_stop_words:
                    keywords.append(phrase)

        return list(set(keywords))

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
        registry = self.get_registry()

        for keyword_index in self.keyword_index:
            # 计算关键词匹配度
            matched_keywords = set(keyword_index.keywords) & instruction_words
            if matched_keywords:
                match_score = len(matched_keywords) / len(keyword_index.keywords)
                # 查找对应的工具定义
                tool = next((t for t in registry.tools if t.name == keyword_index.tool_name), None)
                if tool:
                    matches.append((tool, match_score * keyword_index.weight))

        # 按置信度排序
        matches.sort(key=lambda x: x[1], reverse=True)
        return matches


class RuleEngine:
    """路由规则引擎"""

    _registry = None  # 类级别的共享注册表

    def __init__(self):
        self.routing_rules: List[RoutingRule] = self._load_rules()

    @classmethod
    def get_registry(cls):
        """获取共享的注册表实例"""
        if cls._registry is None:
            cls._registry = SkillRegistry()
        return cls._registry

    def _load_rules(self) -> List[RoutingRule]:
        """加载路由规则"""
        return [
            # 图像理解规则（最高优先级）
            RoutingRule(
                name="image_understanding",
                condition="'描述' in instruction or '场景' in instruction or '理解' in instruction or '整体' in instruction",
                action="image_understanding",
                priority=10
            ),

            # 长尾特征定位规则（一角、边缘等精确定位场景，优先级最高）
            RoutingRule(
                name="locate_feature_precise",
                condition="'一角' in instruction or '边缘' in instruction or '中心点' in instruction or '拐点' in instruction",
                action="locate_feature",
                priority=8
            ),

            # 开放世界检测规则（找出所有、检测长尾目标）
            # 注意：船只尾迹是长尾特征，不是标准类别，应该用 open_world_detect
            RoutingRule(
                name="open_world_detect",
                condition="('尾迹' in instruction or '炸毁' in instruction or '破损' in instruction or '异常' in instruction) and ('找出' in instruction or '检测' in instruction or '所有' in instruction) and '高亮' not in instruction and '分割' not in instruction and '一角' not in instruction",
                action="open_world_detect",
                priority=9  # 提高优先级，高于 detect_closed_set
            ),

            # 长尾特征定位规则（尾迹等长尾特征，优先级较高）
            RoutingRule(
                name="locate_feature",
                condition="'尾迹' in instruction or ('炸毁' in instruction and '一角' not in instruction) or ('破损' in instruction and '找出' not in instruction) or ('异常' in instruction and '找出' not in instruction)",
                action="locate_feature",
                priority=7
            ),

            # 标准类别检测规则（扩展类别列表）
            RoutingRule(
                name="detect_closed_set",
                condition="'船只' in instruction or '飞机' in instruction or '车辆' in instruction or '机场' in instruction or '跑道' in instruction or '桥梁' in instruction or '港口' in instruction or '体育场' in instruction",
                action="detect_closed_set",
                priority=3
            ),

            # 分割规则（检测+分割联动）
            RoutingRule(
                name="segment_by_box",
                condition="'分割' in instruction and ('检测' in instruction or '船只' in instruction or '飞机' in instruction or '车辆' in instruction)",
                action="segment_by_box",
                priority=2
            ),

            # 高亮规则（支持更多场景）
            RoutingRule(
                name="segment_by_point",
                condition="'高亮' in instruction",
                action="segment_by_point",
                priority=2
            ),

            # 运动状态分析规则
            RoutingRule(
                name="locate_motion",
                condition="'运动' in instruction and '船只' in instruction",
                action="locate_feature",
                priority=5
            ),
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
        # 标准类别列表（rf_detr支持的类别）
        standard_classes = ['ship', 'airplane', 'vehicle', 'bridge', 'stadium', 'storage_tank',
                           'harbor', 'ground_track_field', 'tennis_court', 'basketball_court',
                           'baseball_diamond', 'soccer_ball_field', 'roundabout', 'swimming_pool',
                           'helicopter', '船只', '飞机', '车辆', '桥梁', '体育场', '储油罐',
                           '港口', '田径场', '网球场', '篮球场', '棒球场', '足球场', '环岛', '游泳池', '直升机']

        matched_tools = []

        for rule in self.routing_rules:
            if not rule.enabled:
                continue

            try:
                # 评估条件，传入standard_classes到eval上下文
                if eval(rule.condition, {"instruction": instruction, "session": session, "standard_classes": standard_classes}):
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

        # 3. 合并结果（使用工具名称去重）
        seen_tool_names = set()
        all_matches = []

        # 先添加关键词匹配结果
        for tool, score in keyword_matches:
            if tool.name not in seen_tool_names:
                seen_tool_names.add(tool.name)
                all_matches.append((tool, score))

        # 再添加规则匹配结果
        for tool in rule_matches:
            if tool.name not in seen_tool_names:
                seen_tool_names.add(tool.name)
                all_matches.append((tool, 0))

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

        # 检测联动任务模式，直接返回多个工具
        joint_tools = self._detect_joint_task(user_instruction, routing_result.tools)
        if joint_tools:
            if verbose:
                print("【联动任务检测】检测到联动任务，直接返回多工具调用")
            return self._format_tools_for_llm(joint_tools)

        # 根据路由模式决定是否使用LLM辅助
        if self.config.routing_mode == "llm" or (self.config.routing_mode == "hybrid" and routing_result.confidence < 0.7):
            return self._llm_routing(routing_result, user_instruction, session)

        # 直接返回路由结果
        return self._format_tools_for_llm(routing_result.tools)

    def _detect_joint_task(self, instruction: str, available_tools: List[ToolDefinition]) -> List[ToolDefinition]:
        """
        检测联动任务模式，返回需要联动的工具列表

        Args:
            instruction: 用户指令
            available_tools: 可用工具列表

        Returns:
            List[ToolDefinition]: 联动工具列表，如果不是联动任务返回空列表
        """
        # 获取工具名称列表
        tool_names = [t.name for t in available_tools]

        # 获取完整的工具注册表（用于获取未匹配的工具）
        registry = SkillRegistry()
        all_tools = {t.name: t for t in registry.tools}

        result = []

        # 检测"检测+机场/跑道"联动（检测后通常需要分割）
        # 注意：这个条件放在最前面，优先处理
        if '检测' in instruction and ('机场' in instruction or '跑道' in instruction):
            detect_tool = all_tools.get('detect_closed_set')
            segment_tool = all_tools.get('segment_by_box')
            if detect_tool and segment_tool:
                result.extend([detect_tool, segment_tool])
                return result  # 直接返回

        # 检测"尾迹+高亮"联动（特殊处理：尾迹是长尾特征，优先级最高）
        if '尾迹' in instruction and '高亮' in instruction:
            locate_tool = all_tools.get('locate_feature')
            segment_tool = all_tools.get('segment_by_point')
            if locate_tool and segment_tool:
                result.extend([locate_tool, segment_tool])
                return result  # 直接返回，避免后续条件干扰

        # 检测"检测+分割"联动（明确包含"检测"和"分割"关键词）
        if ('检测' in instruction or '统计' in instruction) and '分割' in instruction:
            if 'detect_closed_set' in tool_names and 'segment_by_box' in tool_names:
                detect_tool = next((t for t in available_tools if t.name == 'detect_closed_set'), None)
                segment_tool = next((t for t in available_tools if t.name == 'segment_by_box'), None)
                if detect_tool and segment_tool:
                    result.extend([detect_tool, segment_tool])

        # 检测"定位+高亮"联动（尾迹、特征等长尾目标）
        elif ('找出来' in instruction or '定位' in instruction) and '高亮' in instruction:
            # 检查是否是长尾特征（尾迹、炸毁、破损等）
            is_long_tail = any(kw in instruction for kw in ['尾迹', '炸毁', '破损', '异常', '一角', '边缘'])
            if is_long_tail and 'locate_feature' in tool_names and 'segment_by_point' in tool_names:
                locate_tool = next((t for t in available_tools if t.name == 'locate_feature'), None)
                segment_tool = next((t for t in available_tools if t.name == 'segment_by_point'), None)
                if locate_tool and segment_tool:
                    result.extend([locate_tool, segment_tool])

        # 检测"分割+标准类别"联动（分割图中的船只、飞机等）
        elif '分割' in instruction and any(cls in instruction for cls in ['船只', '飞机', '车辆']):
            # 如果指令中没有"检测"关键词，但也需要检测
            if 'detect_closed_set' in tool_names and 'segment_by_box' in tool_names:
                detect_tool = next((t for t in available_tools if t.name == 'detect_closed_set'), None)
                segment_tool = next((t for t in available_tools if t.name == 'segment_by_box'), None)
                if detect_tool and segment_tool:
                    result.extend([detect_tool, segment_tool])

        # 检测"运动+高亮"联动
        elif '运动' in instruction and '高亮' in instruction:
            if 'locate_feature' in tool_names and 'segment_by_point' in tool_names:
                locate_tool = next((t for t in available_tools if t.name == 'locate_feature'), None)
                segment_tool = next((t for t in available_tools if t.name == 'segment_by_point'), None)
                if locate_tool and segment_tool:
                    result.extend([locate_tool, segment_tool])

        return result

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
            # 注意：不使用 tool_choice="auto"，因为这可能导致只返回单个工具
            # 让LLM根据system prompt自主决定返回多个工具调用
            response = self.client.chat.completions.create(
                model=self.config.model,
                messages=messages,
                tools=self._format_tools_for_llm(routing_result.tools),
                temperature=self.config.temperature,
                top_p=self.config.top_p,
                max_tokens=self.config.max_tokens
            )

            # 提取工具调用
            tool_calls = response.choices[0].message.tool_calls
            return tool_calls if tool_calls else self._format_tools_for_llm(routing_result.tools)

        except Exception as e:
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
【重要】如果任务需要多个步骤（如"检测并分割"、"定位并高亮"），必须返回多个tool_call！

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
1. 标准类别检测（船只、飞机、车辆等）：使用 detect_closed_set
2. 非标准类别检测（尾迹、炸毁建筑等）：使用 open_world_detect
3. 长尾特征定位（尾迹位置、一角、边缘等）：使用 locate_feature
4. 像素级分割：使用 segment_by_box 或 segment_by_point
5. 全局场景理解：使用 image_understanding

【联动规则（必须遵循）】
以下场景必须返回多个工具调用：

1. "检测X并分割出来" → 必须返回 [detect_closed_set, segment_by_box]
2. "把X找出来并高亮" → 必须返回 [locate_feature, segment_by_point]
3. "分割图中的X"（X是标准类别）→ 必须返回 [detect_closed_set, segment_by_box]
4. "图中哪些X是运动状态？请高亮" → 必须返回 [locate_feature, segment_by_point]

【联动规划示例】
- 用户："把船只尾迹找出来并高亮"
  → 先用 locate_feature 获取坐标点，再用 segment_by_point 进行分割
- 用户："检测所有的飞机并分割出来"
  → 先用 detect_closed_set 检测飞机，再用 segment_by_box 进行分割

【输出要求】
1. 根据任务复杂度，可能需要返回1个或多个tool_call
2. 每个工具调用必须包含完整的参数
3. 工具调用顺序必须符合逻辑依赖关系
4. 对于联动任务，必须返回所有必要的工具

【重要提示】
当前为智能路由阶段，系统已通过关键词和规则进行了初步筛选。
请仔细分析用户指令，判断是否需要多工具联动。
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