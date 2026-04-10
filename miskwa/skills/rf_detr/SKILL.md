---
tools:
  - name: detect_closed_set
    description: |
      快速闭集目标检测，支持标准遥感类别的高效检测与统计。适用于：
      - 检测已知标准类别：船只(ship)、飞机(airplane)、车辆(vehicle)、桥梁(bridge)、体育场(stadium)、储油罐(storage_tank)等
      - 统计特定类别的数量
      - 快速定位标准物体的位置和边界框
      [限制] 仅支持预定义的闭集类别，超出类别范围的检测任务必须使用 sam3_segmenter 的开放世界检测功能
      [优势] 速度极快，显存占用小，适合大规模批量检测
      [联动] 检测后如需分割，可配合 segment_by_box 使用
    parameters:
      type: object
      properties:
        target_class:
          type: string
          enum: ["ship", "airplane", "vehicle", "bridge", "stadium", "storage_tank", "harbor", "ground_track_field", "tennis_court", "basketball_court", "baseball_diamond", "soccer_ball_field", "roundabout", "swimming_pool", "helicopter"]
          description: 要检测的目标类别，必须是预定义的标准类别之一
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
      - detect
      - count
      - find
      - 船只
      - 飞机
      - 车辆
      - 桥梁
      - ship
      - airplane
      - vehicle
      - bridge
      - 静止
      - 停靠
---

# RF-DETR Skill

## 能力域描述
RF-DETR 是一个轻量化的快速检测模型，专门用于遥感图像中标准类别的高效检测。

## 核心特点
- **闭集检测**：支持预定义的标准遥感类别检测
- **极速推理**：相比其他视觉模型具有显著的速度优势
- **低显存占用**：适合在显存受限的环境下运行
- **准确率优秀**：在标准类别上达到专业级检测精度

## 支持的标准类别
| 类别名称 | 英文标识 |
|---------|---------|
| 船只 | ship |
| 飞机 | airplane |
| 车辆 | vehicle |
| 桥梁 | bridge |
| 体育场 | stadium |
| 储油罐 | storage_tank |
| 港口 | harbor |
| 田径场 | ground_track_field |
| 网球场 | tennis_court |
| 篮球场 | basketball_court |
| 棒球场 | baseball_diamond |
| 足球场 | soccer_ball_field |
| 环岛 | roundabout |
| 游泳池 | swimming_pool |
| 直升机 | helicopter |

## 适用场景
1. **标准类别检测**：用户明确要求检测上述列表中的任一类别
2. **数量统计**：用户要求"统计X有多少个"
3. **快速定位**：需要快速找到标准物体的位置
4. **批量检测**：需要对多张图片进行相同类别的检测

## 不适用场景
- 检测标准类别之外的物体 → 必须使用 sam3_segmenter 的 open_world_detect
- 需要像素级分割 → 使用 sam3_segmenter 的分割工具
- 需要精确定位特殊特征 → 使用 molmo2_locator

## 调用示例
```
用户指令："统计船只数量"
路由决策：detect_closed_set(target_class="ship", output_format="count")

用户指令："找出所有的飞机"
路由决策：detect_closed_set(target_class="airplane", output_format="boxes")

用户指令："统计图中有多少辆车"
路由决策：detect_closed_set(target_class="vehicle", output_format="count")
```

## 与其他 Skill 的联动规则
- 当用户提到的目标不在标准类别列表中时，必须调用 sam3_segmenter 的开放世界检测
- 当用户需要进一步对检测结果进行分割时，可以将检测框传给 sam3_segmenter 的 box_prompt 工具
