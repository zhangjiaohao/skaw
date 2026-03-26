# Qwen VQA Skill - 快速入门

Qwen VQA 是 Router 主脑自带的视觉问答能力，专门处理需要全局场景理解和泛文本推理的任务。

## 功能概述

- **全局理解**：能够理解整幅图像的综合场景信息
- **开放问答**：支持任意自然语言问题的问答
- **综合推理**：适合处理多目标、多特征的复杂场景分析

## 基本用法

```python
from miskwa.skills.qwen_vqa import QwenVQA

# 初始化VQA工具
vqa = QwenVQA()

# 使用图像理解功能
result = vqa.image_understanding(
    prompt="描述这张图的场景",
    context="这是一张遥感图像"
)
```

## 依赖要求

- Python 3.8+
- PyTorch 1.9.0+
- Transformers 4.20.0+

## 安装

```bash
pip install torch transformers
```

## 注意事项

- 此工具为 Router 自身 VQA 能力，用于非结构化的图文综合推理任务
- 对于需要精确目标检测的任务，请使用 rf_detr skill
- 对于需要像素级分割的任务，请使用 sam3_segmenter skill
- 对于需要长尾特征定位的任务，请使用 molmo2_locator skill

## 联动建议

- 与 rf_detr 结合：先检测目标，再进行场景理解
- 与 sam3_segmenter 结合：先分割区域，再进行局部理解
- 与 molmo2_locator 结合：先定位特征，再进行详细分析

## 贡献

欢迎提交问题报告和功能建议！