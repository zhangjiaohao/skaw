"""
MiSKWA 数据模型

定义统一的标准化数据结构，用于整个系统的数据交换和状态管理。
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Dict, Any, Optional
from enum import Enum


class MessageType(Enum):
    """消息类型枚举"""
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    TOOL = "tool"


@dataclass
class Message:
    """消息记录数据类"""
    role: MessageType
    content: str
    timestamp: datetime = field(default_factory=datetime.now)
    tools: List[Dict[str, Any]] = field(default_factory=list)
    tool_results: Dict[str, Any] = field(default_factory=dict)


@dataclass
class RuntimeSession:
    """运行时会话数据类"""
    session_id: str
    user_id: str
    history: List[Message] = field(default_factory=list)
    context: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class RouterConfig:
    """路由器配置数据类"""
    model: str = "qwen3.5-27b"
    api_base: str = "http://127.0.0.1:8000/v1"
    api_key: str = "sk-no-key-required"
    temperature: float = 0.1
    top_p: float = 0.8
    max_tokens: int = 2048
    routing_mode: str = "hybrid"  # 'llm', 'keyword', 'hybrid'
    max_history: int = 10


@dataclass
class RuntimeConfig:
    """运行时配置数据类"""
    max_sessions: int = 100
    session_timeout: int = 3600  # 秒
    auto_save: bool = True
    logging_level: str = "INFO"
    storage_path: str = "./sessions"


@dataclass
class SkillMetadata:
    """技能元数据"""
    name: str
    description: str = ""
    version: str = "1.0.0"
    author: str = ""
    keywords: List[str] = field(default_factory=list)
    permissions: List[str] = field(default_factory=list)


@dataclass
class ToolDefinition:
    """工具定义数据类"""
    name: str
    description: str
    parameters: Dict[str, Any]
    skill_name: str
    skill_path: str
    keywords: List[str] = field(default_factory=list)
    permissions: List[str] = field(default_factory=list)
    version: str = "1.0.0"


@dataclass
class RoutingRule:
    """路由规则数据类"""
    name: str
    condition: str  # Python 条件表达式
    action: str  # 工具名称或操作
    priority: int = 1
    enabled: bool = True


@dataclass
class KeywordIndex:
    """关键词索引数据类"""
    tool_name: str
    keywords: List[str]
    weight: float = 1.0


@dataclass
class RoutingResult:
    """路由结果数据类"""
    tools: List[ToolDefinition]
    matched_keywords: List[str]
    applied_rules: List[str]
    confidence: float
    routing_time: float