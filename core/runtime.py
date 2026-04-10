"""
MiSKWA 运行时系统

提供会话管理、历史记录和运行时环境管理功能。
"""

import json
import os
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Any, List, Optional
from threading import Lock

from .models import RuntimeSession, Message, RuntimeConfig
from .config import get_runtime_config


class SessionManager:
    """会话管理器"""

    def __init__(self, config: Optional[RuntimeConfig] = None):
        """
        初始化会话管理器

        Args:
            config: 运行时配置
        """
        self.config = config or get_runtime_config()
        self.sessions: Dict[str, RuntimeSession] = {}
        self.session_lock = Lock()
        self._load_sessions()

    def create_session(self, user_id: str, session_id: Optional[str] = None) -> RuntimeSession:
        """
        创建新的运行时会话

        Args:
            user_id: 用户ID
            session_id: 会话ID，如果为None则自动生成

        Returns:
            RuntimeSession: 新创建的会话
        """
        with self.session_lock:
            if session_id is None:
                session_id = self._generate_session_id()

            if session_id in self.sessions:
                raise ValueError(f"Session already exists: {session_id}")

            session = RuntimeSession(
                session_id=session_id,
                user_id=user_id,
                created_at=datetime.now(),
                updated_at=datetime.now()
            )

            self.sessions[session_id] = session
            self._save_session(session)

            return session

    def get_session(self, session_id: str) -> Optional[RuntimeSession]:
        """
        获取现有会话

        Args:
            session_id: 会话ID

        Returns:
            RuntimeSession: 会话对象，如果不存在返回None
        """
        with self.session_lock:
            session = self.sessions.get(session_id)
            if session:
                # 检查会话是否过期
                if self._is_session_expired(session):
                    self.delete_session(session_id)
                    return None

                # 更新最后访问时间
                session.updated_at = datetime.now()
                self._save_session(session)

            return session

    def update_session(self, session: RuntimeSession):
        """
        更新会话

        Args:
            session: 要更新的会话
        """
        with self.session_lock:
            if session.session_id in self.sessions:
                session.updated_at = datetime.now()
                self.sessions[session.session_id] = session
                self._save_session(session)

    def delete_session(self, session_id: str):
        """
        删除会话

        Args:
            session_id: 会话ID
        """
        with self.session_lock:
            if session_id in self.sessions:
                del self.sessions[session_id]
                self._delete_session_file(session_id)

    def add_message(self, session_id: str, message: Message):
        """
        向会话添加消息

        Args:
            session_id: 会话ID
            message: 消息对象
        """
        session = self.get_session(session_id)
        if session:
            session.history.append(message)
            session.updated_at = datetime.now()

            # 限制历史记录数量
            if len(session.history) > self.config.max_history:
                session.history = session.history[-self.config.max_history:]

            self.update_session(session)

    def get_session_history(self, session_id: str, limit: int = 10) -> List[Message]:
        """
        获取会话历史记录

        Args:
            session_id: 会话ID
            limit: 返回的最大消息数

        Returns:
            List[Message]: 历史消息列表
        """
        session = self.get_session(session_id)
        if session:
            return session.history[-limit:] if session.history else []
        return []

    def _generate_session_id(self) -> str:
        """生成唯一的会话ID"""
        timestamp = int(time.time() * 1000)
        return f"session_{timestamp}"

    def _is_session_expired(self, session: RuntimeSession) -> bool:
        """检查会话是否过期"""
        if not self.config.session_timeout:
            return False

        expiration_time = session.updated_at + timedelta(seconds=self.config.session_timeout)
        return datetime.now() > expiration_time

    def _load_sessions(self):
        """从存储加载所有会话"""
        storage_path = Path(self.config.storage_path)
        if not storage_path.exists():
            storage_path.mkdir(parents=True, exist_ok=True)
            return

        for session_file in storage_path.glob("session_*.json"):
            try:
                with open(session_file, 'r', encoding='utf-8') as f:
                    session_data = json.load(f)
                    session = RuntimeSession(**session_data)
                    self.sessions[session.session_id] = session
            except (json.JSONDecodeError, IOError) as e:
                print(f"[WARNING] Failed to load session {session_file}: {e}")

    def _save_session(self, session: RuntimeSession):
        """保存会话到存储"""
        if not self.config.auto_save:
            return

        storage_path = Path(self.config.storage_path)
        storage_path.mkdir(parents=True, exist_ok=True)

        session_file = storage_path / f"{session.session_id}.json"
        try:
            with open(session_file, 'w', encoding='utf-8') as f:
                json.dump(session.__dict__, f, default=str, indent=2)
        except IOError as e:
            print(f"[ERROR] Failed to save session {session.session_id}: {e}")

    def _delete_session_file(self, session_id: str):
        """删除会话文件"""
        storage_path = Path(self.config.storage_path)
        session_file = storage_path / f"{session_id}.json"

        if session_file.exists():
            try:
                os.remove(session_file)
            except IOError as e:
                print(f"[ERROR] Failed to delete session file {session_file}: {e}")


class MiSKWARuntime:
    """MiSKWA 运行时环境"""

    def __init__(self, config: Optional[RuntimeConfig] = None):
        """
        初始化运行时环境

        Args:
            config: 运行时配置
        """
        self.config = config or get_runtime_config()
        self.session_manager = SessionManager(self.config)
        self._initialized = False

    def initialize(self):
        """初始化运行时环境"""
        if self._initialized:
            return

        # 初始化会话管理器
        self.session_manager = SessionManager(self.config)
        self._initialized = True

    def create_session(self, user_id: str, session_id: Optional[str] = None) -> RuntimeSession:
        """
        创建新的运行时会话

        Args:
            user_id: 用户ID
            session_id: 会话ID，如果为None则自动生成

        Returns:
            RuntimeSession: 新创建的会话
        """
        return self.session_manager.create_session(user_id, session_id)

    def get_session(self, session_id: str) -> Optional[RuntimeSession]:
        """
        获取现有会话

        Args:
            session_id: 会话ID

        Returns:
            RuntimeSession: 会话对象，如果不存在返回None
        """
        return self.session_manager.get_session(session_id)

    def update_session(self, session: RuntimeSession):
        """
        更新会话

        Args:
            session: 要更新的会话
        """
        self.session_manager.update_session(session)

    def delete_session(self, session_id: str):
        """
        删除会话

        Args:
            session_id: 会话ID
        """
        self.session_manager.delete_session(session_id)

    def add_message(self, session_id: str, message: Message):
        """
        向会话添加消息

        Args:
            session_id: 会话ID
            message: 消息对象
        """
        self.session_manager.add_message(session_id, message)

    def get_session_history(self, session_id: str, limit: int = 10) -> List[Message]:
        """
        获取会话历史记录

        Args:
            session_id: 会话ID
            limit: 返回的最大消息数

        Returns:
            List[Message]: 历史消息列表
        """
        return self.session_manager.get_session_history(session_id, limit)

    def cleanup_expired_sessions(self):
        """清理过期的会话"""
        # 会话管理器会在每次访问时自动清理过期会话
        pass


# 全局运行时实例
runtime = MiSKWARuntime()


def get_runtime() -> MiSKWARuntime:
    """获取运行时环境的便捷函数"""
    return runtime


def get_session(session_id: str) -> Optional[RuntimeSession]:
    """获取会话的便捷函数"""
    return runtime.get_session(session_id)