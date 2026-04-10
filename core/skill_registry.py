"""
MiSKWA Skill Registry

[Innovation 2] 目录化与 Markdown 驱动的 Skill 挂载：
系统扫描 miskwa/skills/ 目录，每个大模型/能力域是一个独立文件夹，
以 SKILL.md 为入口。本模块负责解析 SKILL.md 的 YAML 头，
生成 OpenAI 兼容的 tools 列表。
"""
import os
import yaml
import re
from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field

from .models import ToolDefinition, KeywordIndex, SkillMetadata


@dataclass
class SkillRegistry:
    """
    Skill 注册表管理器

    职责：
    1. 递归扫描 miskwa/skills/ 目录
    2. 解析每个 SKILL.md 的 YAML 头
    3. 转换为 OpenAI tools 格式
    4. 提供统一接口供 router 调用
    5. 构建关键词索引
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
        self.skills: Dict[str, SkillMetadata] = {}
        self.keyword_index: List[KeywordIndex] = []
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

        print(f"[INFO] Loaded {len(self.tools)} tools from {len(self.skills)} skills")
        self._build_keyword_index()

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

            # 提取技能元数据
            skill_metadata = SkillMetadata(
                name=skill_name,
                description=skill_data.get('description', ''),
                version=skill_data.get('version', '1.0.0'),
                author=skill_data.get('author', ''),
                keywords=skill_data.get('keywords', []),
                permissions=skill_data.get('permissions', [])
            )
            self.skills[skill_name] = skill_metadata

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
                    skill_path=str(md_file.parent),
                    keywords=tool_data.get('keywords', []),
                    permissions=tool_data.get('permissions', []),
                    version=tool_data.get('version', '1.0.0')
                )
                self.tools.append(tool_def)

            print(f"[INFO] Loaded {len(skill_data['tools'])} tools from skill: {skill_name}")

        except Exception as e:
            print(f"[ERROR] Failed to parse {md_file}: {e}")

    def _build_keyword_index(self):
        """构建关键词索引（支持中英文）"""
        self.keyword_index = []

        # 中文停用词
        chinese_stop_words = {'的', '是', '在', '有', '和', '了', '与', '对', '这', '那', '个', '中', '为',
                              '以', '及', '等', '到', '从', '被', '把', '将', '能', '会', '可以', '需要',
                              '要', '请', '用', '这', '那', '此', '该', '其', '它', '他', '她', '们'}
        english_stop_words = {'the', 'and', 'or', 'in', 'on', 'at', 'to', 'for', 'with', 'by',
                              'a', 'an', 'is', 'are', 'was', 'were', 'be', 'been', 'being'}

        for tool in self.tools:
            # 从工具描述和关键词中提取关键词
            all_keywords = set(tool.keywords)

            # 提取英文单词
            description_words = re.findall(r'\b[a-zA-Z]+\b', tool.description.lower())
            all_keywords.update([w for w in description_words if len(w) > 2 and w not in english_stop_words])

            # 提取中文词语（2-4字）
            chinese_phrases = re.findall(r'[\u4e00-\u9fff]+', tool.description)
            for phrase in chinese_phrases:
                if 2 <= len(phrase) <= 4 and phrase not in chinese_stop_words:
                    all_keywords.add(phrase)

            if all_keywords:
                self.keyword_index.append(KeywordIndex(
                    tool_name=tool.name,
                    keywords=list(all_keywords),
                    weight=1.0
                ))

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

    def get_keyword_index(self) -> List[KeywordIndex]:
        """获取关键词索引"""
        return self.keyword_index

    def get_skill_metadata(self, skill_name: str) -> Optional[SkillMetadata]:
        """
        获取技能元数据

        Args:
            skill_name: 技能名称

        Returns:
            SkillMetadata 对象，如果不存在返回None
        """
        return self.skills.get(skill_name)

    def _get_skill_names(self) -> List[str]:
        """获取所有已加载的技能名称"""
        return list(self.skills.keys())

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
            skill_meta = self.skills.get(skill_name, SkillMetadata(name=skill_name))
            print(f"\n[{skill_name} v{skill_meta.version}]")
            print(f"  Description: {skill_meta.description}")
            print(f"  Author: {skill_meta.author}")
            print(f"  Keywords: {', '.join(skill_meta.keywords) if skill_meta.keywords else 'None'}")
            for tool_name in tool_names:
                print(f"  - {tool_name}")

        print(f"\nTotal: {len(self.tools)} tools across {len(skill_groups)} skills")
        print(f"Keyword index size: {len(self.keyword_index)} entries")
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

    # 打印关键词索引示例
    print("\nKeyword Index Example:")
    print("="*60)
    for index in registry.get_keyword_index()[:3]:  # 打印前 3 个索引项
        print(f"Tool: {index.tool_name}")
        print(f"Keywords: {', '.join(index.keywords)}")
        print()


if __name__ == "__main__":
    main()