---
tools:
  - name: segment_by_point
    description: |
      基于点提示的精确像素级分割。适用于：
      - 对指定点位置的目标进行精细分割
      - 提取目标的精确轮廓
      - 对 molmo2_locator 定位的坐标点进行分割
      - 高亮显示特定目标的像素区域
      [优势] 分割精度极高，可达到像素级精度
      [典型联动] 与 molmo2_locator 配合：先用 molmo2_locator 获取坐标点，再用此工具进行分割
    parameters:
      type: object
      properties:
        point_coordinates:
          type: string
          description: 坐标点信息，格式为 "x,y" 或引用前置步骤的输出，如 "from:molmo2_locator_locate_feature"
        multi_object:
          type: boolean
          default: false
          description: 是否允许分割多个对象（当点位于模糊边界时）
        output_format:
          type: string
          enum: ["mask", "contour", "both"]
          default: "both"
          description: 输出格式：mask(二值掩码)、contour(轮廓坐标)、both(两者皆有)
      required: ["point_coordinates"]
    keywords:
      - 分割
      - 高亮
      - 标出
      - segment
      - point
      - 轮廓
      - 掩码

  - name: segment_by_box
    description: |
      基于框提示的区域分割。适用于：
      - 对指定边界框内的目标进行分割
      - 对 rf_detr 检测到的目标进行精细分割
      - 提取框内目标的精确轮廓
      [优势] 结合检测框使用，可实现"检测+分割"的完整流程
      [典型联动] 与 rf_detr 配合：先用 rf_detr_detect 获取检测框，再用此工具进行分割
    parameters:
      type: object
      properties:
        box_coordinates:
          type: string
          description: 边界框坐标，格式为 "x1,y1,x2,y2" 或引用前置步骤的输出
        output_format:
          type: string
          enum: ["mask", "contour", "both"]
          default: "both"
          description: 输出格式：mask(二值掩码)、contour(轮廓坐标)、both(两者皆有)
      required: ["box_coordinates"]
    keywords:
      - 分割
      - segment
      - box
      - 框
      - 轮廓
      - 掩码
      - 运动船只

  - name: open_world_detect
    description: |
      开放世界目标检测，支持任意类别的物体检测。适用于：
      - 检测 rf_detr 标准类别之外的物体
      - 检测长尾、小众或自定义定义的类别
      - 用户使用自然语言描述目标时的自由检测
      [对比优势] 相比 rf_detr，可检测任意类别；相比 molmo2_locator，可返回检测框而非单点
      [限制] 推理速度慢于 rf_detr，但功能更通用
      [使用原则] 当用户的目标不属于 rf_detr 的标准类别时，必须调用此工具
    parameters:
      type: object
      properties:
        target_description:
          type: string
          description: 目标物体的自然语言描述，如"船只尾迹"、"被炸毁的仓库"、"异常区域"等
        confidence_threshold:
          type: number
          default: 0.3
          description: 检测置信度阈值，范围 0-1（开放世界检测建议使用较低阈值）
        max_detections:
          type: integer
          default: 10
          description: 最多返回的检测框数量
        output_format:
          type: string
          enum: ["boxes", "masks", "both"]
          default: "boxes"
          description: 输出格式：boxes(仅检测框)、masks(分割掩码)、both(两者皆有)
      required: ["target_description"]
    keywords:
      - 尾迹
      - 开放
      - 自定义
      - 炸毁
      - 异常
      - open
      - world
      - 船只尾迹
      - 任意类别
keywords:
  - 分割
  - segment
  - 开放世界
  - 万物分割
  - 掩码
  - 轮廓
---

# SAM3 Segmenter Skill

## 能力域描述
SAM3 (Segment Anything Model v3) 是当前最强的图像分割模型，具备万物分割能力和开放世界检测能力。

## 核心特点
- **万物分割**：可以对图像中的任何物体进行精确分割
- **多种提示方式**：支持点提示、框提示、文本提示
- **开放世界检测**：不受预定义类别限制，可检测任意物体
- **像素级精度**：分割结果达到像素级精度

## 三大工具能力对比

| 工具名称 | 输入类型 | 主要用途 | 速度 | 精度 |
|---------|---------|---------|------|------|
| segment_by_point | 点坐标 | 精确分割指定点位置的目标 | 快 | 极高 |
| segment_by_box | 边界框 | 分割框内目标 | 快 | 极高 |
| open_world_detect | 文本描述 | 自由检测任意类别 | 慢 | 高 |

## 适用场景

### segment_by_point 适用于：
1. **高亮显示**：用户说"把X找出来并高亮"
2. **精确分割**：需要像素级精度的分割结果
3. **molmo2 联动**：与 molmo2_locator 配合完成"定位→分割"流程

### segment_by_box 适用于：
1. **检测后分割**：对 rf_detr 的检测结果进行精细分割
2. **区域分割**：用户指定某个区域的分割需求
3. **批量分割**：对多个检测框进行分割

### open_world_detect 适用于：
1. **非标准类别**：用户提到的目标不在 rf_detr 标准类别列表中
2. **长尾概念**：如"船只尾迹"、"被炸毁的建筑一角"等
3. **自定义定义**：用户用自己的语言描述目标特征
4. **自由检测**：用户不确定类别名称，仅提供描述

## 工具选择决策树

```
用户指令
├─ 是否在 rf_detr 标准类别列表中？
│  ├─ 是 → rf_detr_detect
│  └─ 否 → 继续
├─ 是否需要精确坐标定位？
│  ├─ 是 → molmo2_locator_locate_feature → segment_by_point
│  └─ 否 → 继续
├─ 是否提供了边界框或检测框？
│  ├─ 是 → segment_by_box
│  └─ 否 → open_world_detect
```

## 调用示例

### 简单分割
```
用户指令："把红框内的车辆分割出来"
路由决策：segment_by_box(box_coordinates="100,200,300,400")
```

### 联动示例（定位+分割）
```
用户指令："把船只尾迹找出来并高亮"
路由决策：
1. molmo2_locator_locate_feature(target_description="船只尾迹")
2. segment_by_point(point_coordinates="from:step_1_output")
```

### 联动示例（检测+分割）
```
用户指令："检测所有的飞机并分割出来"
路由决策：
1. rf_detr_detect(target_class="airplane", output_format="boxes")
2. segment_by_box(box_coordinates="from:step_1_output")
```

### 开放世界检测
```
用户指令："找出所有的船只尾迹"
路由决策：open_world_detect(target_description="船只尾迹", output_format="boxes")

用户指令："检测被炸毁的建筑"
路由决策：open_world_detect(target_description="被炸毁的建筑", output_format="masks")
```

## 性能注意事项
- [Innovation 1] SAM3 模型较大（约 2.4GB），需要通过 setup/teardown 管理显存生命周期
- open_world_detect 推理时间较长，建议仅在必要时使用
- 对于大批量标准类别检测，优先使用 rf_detr
