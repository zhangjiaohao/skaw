---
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
---

# Qwen VQA Skill

## 能力域描述
Qwen VQA 是 Router 主脑自带的视觉问答能力，专门处理需要全局场景理解和泛文本推理的任务。

## 核心特点
- **全局理解**：能够理解整幅图像的综合场景信息
- **开放问答**：支持任意自然语言问题的问答
- **综合推理**：适合处理多目标、多特征的复杂场景分析

## 适用场景
1. **场景描述**：用户要求"描述这张图片中的场景"
2. **开放问答**：用户提出非特定目标的综合性问题
3. **复杂推理**：需要结合多个视觉信息进行逻辑推理的任务
4. **非工具化任务**：不需要调用其他检测/分割模型的纯理解任务

## 不适用场景
- 需要精确目标检测的任务 → 使用 rf_detr
- 需要像素级分割的任务 → 使用 sam3_segmenter
- 需要长尾特征定位的任务 → 使用 molmo2_locator

## 调用示例
```
用户指令："描述这张图的场景"
路由决策：image_understanding(prompt="描述这张图的场景")

用户指令："这张图中有什么主要的地物类型？"
路由决策：image_understanding(prompt="这张图中有什么主要的地物类型？")
```
