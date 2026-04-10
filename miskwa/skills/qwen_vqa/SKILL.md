---
name: qwen_vqa
description: 全局图像场景描述与泛文本问答
version: 1.0.0
author: MiSKWA Team
license: MIT
dependencies:
  python: ">=3.8"
  torch: ">=1.9.0"
  transformers: ">=4.20.0"
tools:
  - name: image_understanding
    description: |
      全局图像场景描述与泛文本问答。适用于：
      - 对整幅遥感图像进行场景级理解和描述
      - 回答关于图像内容的开放性问题
      - 综合分析多目标、多特征的复杂场景
      [注意] 此工具为 Router 自身 VQA 能力，用于非结构化的图文综合推理任务
    parameters:
      type: object
      properties:
        prompt:
          type: string
          description: 用户提出的自然语言问题或描述请求
        context:
          type: string
          description: 可选的上下文信息，帮助理解场景
      required: ["prompt"]
    keywords:
      - 描述
      - 场景
      - 理解
      - 整体
      - describe
      - explain
      - understand
      - analyze
      - 场景信息
keywords:
  - 描述
  - 场景
  - 理解
  - 整体
  - describe
  - explain
  - understand
  - analyze
  - VQA
  - 问答
---

# Qwen VQA Skill

Qwen VQA 是 Router 主脑自带的视觉问答能力，专门处理需要全局场景理解和泛文本推理的任务。

## 核心功能

- **全局理解**：能够理解整幅图像的综合场景信息
- **开放问答**：支持任意自然语言问题的问答
- **综合推理**：适合处理多目标、多特征的复杂场景分析

## 使用说明

详细的使用说明、配置选项和示例请参考：
- [README.md](README.md) - 快速入门
- [CONFIG.md](CONFIG.md) - 配置说明
- [EXAMPLES.md](EXAMPLES.md) - 使用示例

## 目录结构

```
qwen_vqa/
├── SKILL.md              # 主文档（当前文件）
├── README.md            # 快速入门
├── CONFIG.md           # 配置说明
├── EXAMPLES.md         # 使用示例
├── scripts/           # 工具脚本
│   └── image_understanding.py
├── resources/         # 资源文件
│   └── prompts/       # 提示词模板
└── tests/             # 测试文件
    └── test_image_understanding.py
```

## 联动建议

- 与 rf_detr 结合：先检测目标，再进行场景理解
- 与 sam3_segmenter 结合：先分割区域，再进行局部理解
- 与 molmo2_locator 结合：先定位特征，再进行详细分析

## 调用示例

```
用户指令："描述这张图的场景"
路由决策：image_understanding(prompt="描述这张图的场景")

用户指令："这张图中有什么主要的地物类型？"
路由决策：image_understanding(prompt="这张图中有什么主要的地物类型？")

用户指令："用自然语言描述图像的整体场景信息"
路由决策：image_understanding(prompt="用自然语言描述图像的整体场景信息")
```
