"""
MiSKWA Skill Registry

[Innovation 2] 目录化与 Markdown 驱动的 Skill 挂载：
系统扫描 miskwa/skills/ 目录，每个大模型/能力域是一个独立文件夹，
以 SKILL.md 为入口。本模块负责解析 SKILL.md 的 YAML 头，
生成 OpenAI 兼容的 tools 列表。
"""

import os
import yaml
from pathlib import Path
from typing import List, Dict, Any
from dataclasses import dataclass


@dataclass
class ToolDefinition:
    """工具定义数据类"""
    name: str
    description: str
    parameters: Dict[str, Any]
    skill_name: str
    skill_path: str


class SkillRegistry:
    """
    Skill 注册表管理器

    职责：
    1. 递归扫描 miskwa/skills/ 目录
    2. 解析每个 SKILL.md 的 YAML 头
    3. 转换为 OpenAI tools 格式
    4. 提供统一接口供 router 调用
    """

    def __init__(self, skills_dir: str = None):
        """
        初始化 Skill 注册表

        Args:
            skills_dir: 技能目录路径，默认为 miskwa/skills/
        """
        if skills_dir is None:
            # 默认技能目录为项目根目录下的 miskwa/skills/
            project_root = Path(__file__).parent.parent
            self.skills_dir = project_root / "miskwa" / "skills"
        else:
            self.skills_dir = Path(skills_dir)

        self.tools: List[ToolDefinition] = []
        self._load_all_skills()

    def _load_all_skills(self):
        """
        加载所有技能的 SKILL.md 文件

        [Innovation 2] 递归扫描目录，解析 YAML Front Matter
        """
        if not self.skills_dir.exists():
            raise FileNotFoundError(f"Skills directory not found: {self.skills_dir}")

        # 遍历所有子目录，查找 SKILL.md 文件
        for skill_path in self.skills_dir.iterdir():
            if not skill_path.is_dir():
                continue

            skill_md_file = skill_path / "SKILL.md"
            if not skill_md_file.exists():
                print(f"[WARNING] SKILL.md not found in {skill_path}, skipping...")
                continue

            # 解析 SKILL.md
            self._parse_skill_md(skill_md_file, skill_path.name)

        print(f"[INFO] Loaded {len(self.tools)} tools from {len(self._get_skill_names())} skills")

    def _parse_skill_md(self, md_file: Path, skill_name: str):
        """
        解析 SKILL.md 文件，提取 YAML 头中的工具定义

        Args:
            md_file: SKILL.md 文件路径
            skill_name: 技能名称（目录名）
        """
        try:
            with open(md_file, 'r', encoding='utf-8') as f:
                content = f.read()

            # 分离 YAML 头和 Markdown 内容
            if content.startswith('---'):
                # 找到第二个 --- 之间的 YAML 内容
                yaml_end = content.find('---', 3)
                if yaml_end == -1:
                    raise ValueError("Invalid SKILL.md format: missing closing ---")

                yaml_content = content[3:yaml_end].strip()
            else:
                raise ValueError("SKILL.md must start with YAML front matter (---)")

            # 解析 YAML
            skill_data = yaml.safe_load(yaml_content)

            if 'tools' not in skill_data:
                print(f"[WARNING] No tools defined in {md_file}")
                return

            # 提取工具定义
            for tool_data in skill_data['tools']:
                tool_def = ToolDefinition(
                    name=tool_data['name'],
                    description=tool_data['description'],
                    parameters=tool_data.get('parameters', {}),
                    skill_name=skill_name,
                    skill_path=str(md_file.parent)
                )
                self.tools.append(tool_def)

            print(f"[INFO] Loaded {len(skill_data['tools'])} tools from skill: {skill_name}")

        except Exception as e:
            print(f"[ERROR] Failed to parse {md_file}: {e}")

    def get_openai_tools(self) -> List[Dict[str, Any]]:
        """
        生成 OpenAI 兼容的 tools 列表

        Returns:
            OpenAI tools 格式的列表，可直接传给 OpenAI API 的 tools 参数
        """
        openai_tools = []

        for tool in self.tools:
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

    def get_tool_names(self) -> List[str]:
        """获取所有工具名称"""
        return [tool.name for tool in self.tools]

    def get_tool_by_name(self, name: str) -> ToolDefinition:
        """
        根据名称获取工具定义

        Args:
            name: 工具名称

        Returns:
            ToolDefinition 对象

        Raises:
            ValueError: 当工具不存在时
        """
        for tool in self.tools:
            if tool.name == name:
                return tool
        raise ValueError(f"Tool not found: {name}")

    def get_tools_by_skill(self, skill_name: str) -> List[ToolDefinition]:
        """
        获取指定技能的所有工具

        Args:
            skill_name: 技能名称

        Returns:
            该技能的所有工具列表
        """
        return [tool for tool in self.tools if tool.skill_name == skill_name]

    def _get_skill_names(self) -> List[str]:
        """获取所有已加载的技能名称"""
        return list(set(tool.skill_name for tool in self.tools))

    def print_summary(self):
        """打印工具注册表摘要"""
        print("\n" + "="*60)
        print("MiSKWA Skill Registry Summary")
        print("="*60)

        skill_groups = {}
        for tool in self.tools:
            if tool.skill_name not in skill_groups:
                skill_groups[tool.skill_name] = []
            skill_groups[tool.skill_name].append(tool.name)

        for skill_name, tool_names in skill_groups.items():
            print(f"\n[{skill_name}]")
            for tool_name in tool_names:
                print(f"  - {tool_name}")

        print(f"\nTotal: {len(self.tools)} tools across {len(skill_groups)} skills")
        print("="*60 + "\n")


def main():
    """测试函数：打印工具注册表摘要"""
    registry = SkillRegistry()
    registry.print_summary()

    # 打印 OpenAI 工具格式示例
    print("\nOpenAI Tools Format Example:")
    print("="*60)
    import json
    openai_tools = registry.get_openai_tools()
    for tool in openai_tools[:3]:  # 打印前 3 个工具作为示例
        print(json.dumps(tool, indent=2, ensure_ascii=False))
        print()


if __name__ == "__main__":
    main()
