---
tools:
  - name: detect_closed_set
    description: |
      轻量检测工具，仅支持以下5个标准类别：船只、飞机、车辆、桥梁、体育场。
      [严格限制] 不支持检测任何非标准类别，包括但不限于：尾迹、轨迹、炸毁、破损、异常等长尾概念。
      [优势] 速度极快，显存占用极小
      [联动] 检测后如需分割轮廓，可配合 图像分割工具 使用
    parameters:
      type: object
      properties:
        target_class:
          type: string
          enum: ["ship", "airplane", "vehicle", "bridge", "stadium"]
          description: 要检测的目标类别，必须是上述5个标准类别之一
        confidence_threshold:
          type: number
          default: 0.5
          description: 检测置信度阈值，范围 0-1
        output_format:
          type: string
          enum: ["count", "boxes", "both"]
          default: "both"
          description: 输出格式：count(仅数量)、boxes(仅坐标)、both(两者皆有)
      required: ["target_class"]
    keywords:
      - 检测
      - 统计
      - 数量
      - 找出
      - 船只
      - 飞机
      - 车辆
      - 桥梁
      - 体育场
---

# 轻量检测工具

## 能力域
快速目标检测，仅支持5个标准类别：船只、飞机、车辆、桥梁、体育场。

## 联动规则
- 每个标准类别必须独立调用一次轻量检测工具（不能合并多个类别到一次调用）
- 检测多类别后必须联动分割：轻量检测工具(多类) → 图像分割工具
