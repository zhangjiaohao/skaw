# MiSKWA - 星载遥感微智能体系统

## 项目概述

MiSKWA（Micro-Agent for Satellite Keyed Wide-Area）是一个专为星载遥感设计的边缘计算微智能体系统。本项目运行在单张 24GB 显存的边缘算力卡上，通过多模型协同完成复杂的遥感图像理解任务。

### 当前阶段：Phase 1（纯文本路由与任务规划验证）

**核心目标**：验证 Router（主脑）能否仅仅根据自然语言指令，准确规划出跨模型的 SOP 工具调用链（Tool Calls）。

---

## 点

### [Innovation 1] 类Go-Run范式的主模型调用

c驱动的llm，运行环境只有原来的10%

### [Innovation 2] 极端轻量化与显存隔离

大图数据位于 `/root/autodl-tmp/data/DOTA/large_imgs`。由于 24GB 显存已被主脑占据 16GB，底层物理模型必须通过生命周期（setup/teardown）交替驻留显存。


### [Innovation 3] 目录化与 Markdown 驱动的 Skill 挂载

严格遵循 Anthropic 官方的包管理逻辑。系统扫描 `miskwa/skills/` 目录。每个大模型/能力域是一个独立文件夹，以 `SKILL.md` 为入口。

### [Innovation 4] “积木”形式的



### [Innovation 5] 类 OpenClaw 任务调度

大模型仅做意图判断和 DAG（有向无环图）生成，具体的 API 调用通过车道队列（Lane Queue）严格串行执行。
完整的cli管理能力与用户全部信息的接收能力

---



## 项目结构

```
skwa_code/
├── miskwa/
│   └── skills/
│       ├── qwen_vqa/SKILL.md           # Router 自身 VQA 能力
│       ├── rf_detr/SKILL.md            # 轻量检测模型
│       ├── sam3_segmenter/SKILL.md     # 万物分割 + 开放世界检测
│       └── molmo2_locator/SKILL.md     # 长尾精确定位
├── core/
│   ├── skill_registry.py              # Skill 解析与工具注册
│   └── router.py                       # Router 调度主逻辑
├── test_router.py                      # 纯文本测试入口
└── requirements.txt                    # 项目依赖
```

---

## 核心能力域

### 1. Qwen VQA（Router 自身）
- **能力**：全局图像场景描述与泛文本问答
- **适用场景**：场景描述、开放问答、复杂推理
- **工具**：`image_understanding`

### 2. RF-DETR（轻量快速检测）
- **能力**：闭集标准类别检测
- **适用场景**：统计数量、快速定位标准物体
- **支持类别**：船只、飞机、车辆、桥梁、体育场等 15 类
- **工具**：`detect_closed_set`

### 3. SAM3 Segmenter（最强分割）
- **能力**：万物分割 + 开放世界检测
- **适用场景**：精确分割、非标准类别检测
- **工具**：
  - `segment_by_point`：点提示分割
  - `segment_by_box`：框提示分割
  - `open_world_detect`：开放世界检测

### 4. Molmo2 Locator（长尾定位）
- **能力**：长尾特征精确定位
- **适用场景**：难以用框定义的特殊特征定位
- **工具**：`locate_feature`

---

## 工具选择决策树

```
用户指令
├─ 是否在 rf_detr 标准类别列表中？
│  ├─ 是 → rf_detr_detect
│  └─ 否 → 继续
├─ 是否需要精确坐标定位？
│  ├─ 是 → molmo2_locator_locate_feature → sam3_segmenter_segment_by_point
│  └─ 否 → 继续
├─ 是否需要分割？
│  ├─ 是 → sam3_segmenter（根据提示类型选择）
│  └─ 否 → qwen_vqa_image_understanding
```

---

## 环境配置

### 依赖安装

```bash
pip install -r requirements.txt
```

### 前置条件

1. **Qwen3.5-27B 模型服务**：需要本地部署并运行在 `http://127.0.0.1:8000/v1`
2. **Python 版本**：建议 Python 3.8+
3. **依赖库**：见 `requirements.txt`

---

## 使用方法

### 方法 1：运行预设测试用例

```bash
python test_router.py
```

这将运行 6 个预设测试用例，验证 Router 的路由规划能力。

### 方法 2：交互式模式

```bash
python test_router.py --interactive
```

进入交互式模式，可以自由输入自然语言指令测试。

### 方法 3：列出所有工具

```bash
python test_router.py --list-tools
```

查看所有可用的工具及其详细信息。

### 方法 4：直接查询

```bash
python test_router.py --query "把船只尾迹找出来并高亮"
```

直接输入指令并查看路由结果。

---

## 测试用例

| 测试指令 | 预期路由逻辑 |
|----------|--------------|
| "统计图片中的船只数量" | `rf_detr_detect` |
| "把船只尾迹找出来并高亮" | `molmo2_locator` → `sam3_segmenter_segment_by_point` |
| "检测所有的飞机并分割出来" | `rf_detr_detect` → `sam3_segmenter_segment_by_box` |
| "描述这张图的场景" | `image_understanding` |
| "找出被炸毁的仓库的一角" | `molmo2_locator_locate_feature` |
| "找出所有的船只尾迹" | `sam3_open_world_detect` |

---

## API 使用示例

### 直接使用 Router

```python
from core import MiSKWARouter

# 初始化 Router
router = MiSKWARouter()

# 执行路由规划
tool_calls = router.route("把船只尾迹找出来并高亮")

# 查看结果
for tool_call in tool_calls:
    print(f"Tool: {tool_call.function.name}")
    print(f"Args: {tool_call.function.arguments}")
```

### 访问技能注册表

```python
from core import SkillRegistry

# 初始化注册表
registry = SkillRegistry()

# 获取 OpenAI 工具列表
openai_tools = registry.get_openai_tools()

# 列出所有工具
for tool_name in registry.get_tool_names():
    print(tool_name)
```

---

## Phase 1 限制说明

**重要**：当前阶段为纯文本路由验证，有以下限制：

1. ✅ **可以**：规划工具调用序列（Tool Calls）
2. ✅ **可以**：验证 Router 的意图理解和 DAG 生成能力
3. ❌ **不能**：执行实际的模型推理
4. ❌ **不能**：处理实际的图像数据
5. ❌ **不能**：调用底层物理工具（SAM3、Molmo2 等）

---

## 后续计划

### Phase 2：工具执行框架
- 实现车道队列（Lane Queue）调度机制
- 实现模型的生命周期管理（setup/teardown）
- 实现工具的实际调用逻辑

### Phase 3：多模型协同
- 实现真实的跨模型数据流转
- 实现结果聚合与后处理
- 实现完整的端到端工作流

---

## 开发团队

MiSKWA 由航天嵌入式 AI 架构团队开发，专注于星载边缘计算的智能化升级。

---

## 许可证

本项目仅供内部研究使用。
