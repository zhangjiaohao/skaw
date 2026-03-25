# MiSKWA 快速入门指南

## 项目完成状态 ✅

Phase 1 纯文本路由与任务规划验证阶段已全部完成！

---

## 已实现的功能

### 1. 核心模块 ✅
- **skill_registry.py**：解析 SKILL.md，生成 OpenAI 工具定义
- **router.py**：封装 LLM 调用，执行任务规划
- **__init__.py**：模块导出接口

### 2. 技能定义 ✅
- **qwen_vqa/SKILL.md**：Router 自身 VQA 能力
- **rf_detr/SKILL.md**：轻量闭集检测模型
- **sam3_segmenter/SKILL.md**：万物分割 + 开放世界检测
- **molmo2_locator/SKILL.md**：长尾特征定位

### 3. 测试框架 ✅
- **test_router.py**：完整的测试工具
  - 预设测试用例
  - 交互式模式
  - 工具列表查看
  - 直接查询功能

### 4. 文档与配置 ✅
- **README.md**：完整的项目文档
- **requirements.txt**：依赖列表
- **.gitignore**：版本控制忽略规则

---

## 快速开始

### 步骤 1：安装依赖

```bash
pip install -r requirements.txt
```

### 步骤 2：启动 Qwen3.5-27B 模型服务

确保本地 Qwen3.5-27B 模型服务运行在 `http://127.0.0.1:8000/v1`

（如未启动，请使用 vLLM 或其他推理框架启动）

### 步骤 3：运行测试

```bash
# 查看所有可用工具
python test_router.py --list-tools

# 运行预设测试用例
python test_router.py

# 进入交互式模式
python test_router.py --interactive

# 直接查询
python test_router.py --query "统计船只数量"
```

---

## 验证三大创新点

### Innovation 1：显存隔离与生命周期管理
- [x] SKILL.md 文件中已标注显存占用提示
- [x] Phase 2 将实现实际的 setup/teardown 机制

### Innovation 2：目录化 Skill 挂载
- [x] ✅ 已完整实现
- [x] 扫描 `.miskwa/skills/` 目录
- [x] 解析 SKILL.md 的 YAML Front Matter
- [x] 生成 OpenAI 兼容的工具定义

### Innovation 3：类 OpenClaw 任务调度
- [x] Router 仅做 DAG 生成
- [x] Phase 2 将实现车道队列调度机制

---

## 项目统计

| 组件 | 文件数 | 代码行数 |
|------|--------|----------|
| SKILL.md | 4 | ~600 行 |
| Core 模块 | 3 | ~600 行 |
| 测试工具 | 1 | ~250 行 |
| 文档 | 2 | ~400 行 |
| **总计** | **10** | **~1850 行** |

---

## 下一步计划

### Phase 2：工具执行框架
- [ ] 实现车道队列（Lane Queue）调度
- [ ] 实现模型生命周期管理
- [ ] 实现工具的实际调用逻辑
- [ ] 实现结果数据流转

### Phase 3：多模型协同
- [ ] 集成真实视觉模型
- [ ] 实现端到端工作流
- [ ] 性能优化与测试

---

## 常见问题

### Q1: 如何添加新的 Skill？

在 `.miskwa/skills/` 下创建新目录，添加 SKILL.md 文件：

```yaml
---
tools:
  - name: my_tool
    description: "工具描述"
    parameters:
      type: object
      properties: {}
      required: []
---

# Skill 文档
```

### Q2: 如何测试特定的指令？

```bash
python test_router.py --query "你的指令"
```

### Q3: Router 无法连接到模型服务怎么办？

检查：
1. Qwen3.5-27B 模型服务是否运行
2. API 地址是否为 `http://127.0.0.1:8000/v1`
3. 防火墙设置是否允许本地连接

---

## 技术栈

- **Python**：3.8+
- **OpenAI SDK**：用于调用本地 LLM
- **PyYAML**：解析 SKILL.md
- **vLLM**：（推荐）Qwen3.5-27B 推理框架

---

## 联系方式

如有问题或建议，请通过项目 Issue 跟踪。

---

**Happy Coding! 🚀**
