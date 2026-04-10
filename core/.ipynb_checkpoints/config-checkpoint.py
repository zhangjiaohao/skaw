"""
MiSKWA 配置管理

提供统一的配置加载和管理功能，支持多种配置来源。
"""

import json
import os
from pathlib import Path
from typing import Dict, Any, Optional
from .models import RouterConfig, RuntimeConfig


class ConfigManager:
    """配置管理器"""

    def __init__(self, config_path: Optional[str] = None):
        """
        初始化配置管理器

        Args:
            config_path: 配置文件路径，默认为 ~/.miskwa/config.json
        """
        self.config_path = Path(config_path or os.path.expanduser("~/.miskwa/config.json"))
        self._config = self._load_config()

    def _load_config(self) -> Dict[str, Any]:
        """加载配置文件"""
        if self.config_path.exists():
            try:
                with open(self.config_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError) as e:
                print(f"[WARNING] Failed to load config: {e}")

        # 返回默认配置
        return {
            "router": {
                "model": "qwen3.5-27b",
                "api_base": "http://127.0.0.1:8000/v1",
                "api_key": "sk-no-key-required",
                "temperature": 0.1,
                "top_p": 0.8,
                "max_tokens": 2048,
                "routing_mode": "hybrid",
                "max_history": 10
            },
            "runtime": {
                "max_sessions": 100,
                "session_timeout": 3600,
                "auto_save": True,
                "logging_level": "INFO",
                "storage_path": "./sessions"
            }
        }

    def get_router_config(self) -> RouterConfig:
        """获取路由器配置"""
        router_cfg = self._config.get("router", {})
        return RouterConfig(
            model=router_cfg.get("model", "qwen3.5-27b"),
            api_base=router_cfg.get("api_base", "http://127.0.0.1:8000/v1"),
            api_key=router_cfg.get("api_key", "sk-no-key-required"),
            temperature=router_cfg.get("temperature", 0.1),
            top_p=router_cfg.get("top_p", 0.8),
            max_tokens=router_cfg.get("max_tokens", 2048),
            routing_mode=router_cfg.get("routing_mode", "hybrid"),
            max_history=router_cfg.get("max_history", 10)
        )

    def get_runtime_config(self) -> RuntimeConfig:
        """获取运行时配置"""
        runtime_cfg = self._config.get("runtime", {})
        return RuntimeConfig(
            max_sessions=runtime_cfg.get("max_sessions", 100),
            session_timeout=runtime_cfg.get("session_timeout", 3600),
            auto_save=runtime_cfg.get("auto_save", True),
            logging_level=runtime_cfg.get("logging_level", "INFO"),
            storage_path=runtime_cfg.get("storage_path", "./sessions")
        )

    def update_config(self, section: str, key: str, value: Any):
        """更新配置"""
        if section not in self._config:
            self._config[section] = {}

        self._config[section][key] = value
        self._save_config()

    def _save_config(self):
        """保存配置到文件"""
        try:
            # 确保目录存在
            self.config_path.parent.mkdir(parents=True, exist_ok=True)

            with open(self.config_path, 'w', encoding='utf-8') as f:
                json.dump(self._config, f, indent=2, ensure_ascii=False)
        except IOError as e:
            print(f"[ERROR] Failed to save config: {e}")

    def reset_to_default(self):
        """重置为默认配置"""
        self._config = {
            "router": {
                "model": "qwen3.5-27b",
                "api_base": "http://127.0.0.1:8000/v1",
                "api_key": "sk-no-key-required",
                "temperature": 0.1,
                "top_p": 0.8,
                "max_tokens": 2048,
                "routing_mode": "hybrid",
                "max_history": 10
            },
            "runtime": {
                "max_sessions": 100,
                "session_timeout": 3600,
                "auto_save": True,
                "logging_level": "INFO",
                "storage_path": "./sessions"
            }
        }
        self._save_config()


# 全局配置实例
config_manager = ConfigManager()


def get_router_config() -> RouterConfig:
    """获取路由器配置的便捷函数"""
    return config_manager.get_router_config()


def get_runtime_config() -> RuntimeConfig:
    """获取运行时配置的便捷函数"""
    return config_manager.get_runtime_config()