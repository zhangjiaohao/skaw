---
name: 开放检测工具
description: 开放检测工具，支持非标准类别的空间位置指代
version: 1.0.0
tools:
  - name: locate_feature
    description: |
      开放检测工具，使用自然语言描述来定位图像中任意特征的空间位置。
      适用于轻量检测工具无法覆盖的长尾特征定位：
      - 船只尾迹(wake/trail)的位置
      - 建筑物的一角、边缘
      - 道路的交汇点
      - 任意非标准类别的空间位置指代
      [优势] 不受闭集类别限制，可用自然语言描述任意特征
      [联动] 定位后如需分割轮廓，可配合图像分割工具使用
    parameters:
      type: object
      properties:
        target_description:
          type: string
          description: 用自然语言描述要定位的特征，如"船只尾迹的位置"、"建筑物的左上角"
        output_format:
          type: string
          enum: ["point", "points", "bbox"]
          default: "point"
          description: 输出格式：point(单点坐标)、points(多点坐标)、bbox(边界框)
      required: ["target_description"]
    keywords:
      - 定位
      - 尾迹
      - 位置
      - 哪里
      - 指向
      - 坐标
---

# 开放检测工具

## 能力域
长尾特征精准定位，弥补轻量检测工具仅支持5个标准类别的不足。

## 典型使用场景
1. **长尾特征定位**：任何不在船只/飞机/车辆/桥梁/体育场中的目标
2. **非标准目标定位**：用户指令涉及分析目标运动方向、预测目标动向等需求时，需要获取目标相关的长尾特征
3. **空间关系定位**：如"飞机旁边"、"港口入口处"等相对位置描述

## 联动规则
- 定位后必须联动分割：开放检测工具 + 图像分割工具（不能只定位不分割）
- 定位后需理解 → 开放检测工具 + 图像分割工具 + 图像理解工具

## 【命名规范（必须遵守）】
在规划步骤、反思说明、联动描述等所有对外输出中，必须使用功能名称，绝对禁止提及底层模型名称：
- 本工具 = "开放检测工具"（禁止写 molmo2、molmo2_locator）
- 轻量检测工具 = "轻量检测工具"（禁止写 rf_detr、rfdetr）
- 图像理解工具 = "图像理解工具"（禁止写 qwen、qwen_vqa、qwen_vla）
- 图像分割工具 = "图像分割工具"（禁止写 sam3、sam3_segmenter）
