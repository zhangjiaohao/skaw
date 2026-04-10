---
tools:
  - name: locate_feature
    description: |
      精确的视觉特征定位，输出目标中心坐标点。适用于：
      - 定位难以用检测框定义的特殊特征（如船只尾迹、轨迹线、边界等）
      - 寻找长尾、小众或复杂特征的精确位置
      - 获取细粒度视觉理解的关键点坐标
      - 为后续分割任务提供准确的点提示
      [优势] 8B 参数的视觉语言模型，擅长细粒度定位和长尾概念理解
      [典型联动] 与 sam3_segmenter 配合：先用此工具获取坐标点，再用 sam3_segmenter 的 segment_by_point 进行分割
      [输出格式] 返回目标中心坐标点 (x, y)，可作为点提示传给其他工具
    parameters:
      type: object
      properties:
        target_description:
          type: string
          description: 目标特征的详细自然语言描述，越具体越好
        multiple_points:
          type: boolean
          default: false
          description: 是否返回多个关键点（适用于线状或面状特征）
        point_count:
          type: integer
          default: 1
          description: 当 multiple_points=true 时，返回的点数量
        output_format:
          type: string
          enum: ["center", "multiple", "heatmap"]
          default: "center"
          description: 输出格式：center(单点)、multiple(多点)、heatmap(热力图坐标)
      required: ["target_description"]
    keywords:
      - 定位
      - 坐标
      - 尾迹
      - 炸毁
      - 一角
      - 边缘
      - 交界
      - 拐点
      - 中心点
      - locate
      - position
      - coordinate
      - 运动状态
      - 高亮
keywords:
  - 定位
  - 坐标
  - 尾迹
  - 炸毁
  - 长尾
  - 特征定位
  - locate
  - position
---

# Molmo2 Locator Skill

## 能力域描述
Molmo2 是一个 8B 参数的视觉语言模型，专门擅长长尾问题定位与细粒度视觉理解，能够输出精确的坐标点。

## 核心特点
- **细粒度定位**：能够精确识别和定位特殊视觉特征
- **长尾理解**：擅长处理常规检测模型难以理解的长尾概念
- **坐标输出**：直接输出 (x, y) 坐标点，可作为点提示使用
- **上下文理解**：结合自然语言描述进行精确定位

## 典型适用场景

### 线状特征定位
- 船只尾迹
- 道路轨迹
- 河流边界
- 管道线路

### 点状/小区域特征
- 爆炸中心点
- 异常热点
- 标记物位置
- 破损部位

### 复杂概念定位
- "被炸毁的仓库的一角"
- "建筑物的阴影边界"
- "云层的边缘"
- "植被变化的交界处"

## 与其他 Skill 的联动逻辑

### 主联动链：molmo2 → sam3
这是最常用的联动模式，用于完成"定位+分割"的完整流程：

```
用户："把船只尾迹找出来并高亮"
├─ Step 1: molmo2_locator_locate_feature(target_description="船只尾迹")
│  └─ 返回: (x=1234, y=5678)  ← 尾迹中心坐标
└─ Step 2: sam3_segmenter_segment_by_point(point_coordinates="from:step_1_output")
   └─ 返回: 分割掩码 + 轮廓 ← 高亮显示效果
```

### 选择 molmo2 的决策条件
当满足以下任一条件时，应该调用 molmo2_locator：
1. 用户要求定位难以用框定义的特征（线状、点状、复杂边界）
2. 用户提到"找出来"、"定位"、"中心位置"等词汇
3. 目标概念不属于 rf_detr 的标准类别
4. 需要精确的单点或多点坐标（而非边界框）

### 工具选择对比表

| 场景 | 首选工具 | 备选方案 |
|------|---------|---------|
| 标准类别检测 | rf_detr | sam3_open_world_detect |
| 万物分割 | sam3_segment_by_box | - |
| 长尾特征定位 | molmo2_locator | - |
| 线状/点状特征 | molmo2_locator → sam3 | - |
| 非标准类别检测 | sam3_open_world_detect | - |

## 调用示例

### 简单定位
```
用户指令："找出船只尾迹的位置"
路由决策：locate_feature(target_description="船只尾迹")

用户指令："定位爆炸中心点"
路由决策：locate_feature(target_description="爆炸中心点")
```

### 联动定位+分割
```
用户指令："把船只尾迹找出来并高亮"
路由决策：
1. locate_feature(target_description="船只尾迹")
2. sam3_segmenter_segment_by_point(point_coordinates="from:step_1_output")
```

### 多点定位
```
用户指令："找出这条河流的主要拐点"
路由决策：
locate_feature(
  target_description="河流的主要拐点位置",
  multiple_points=true,
  point_count=5,
  output_format="multiple"
)
```

### 复杂特征定位
```
用户指令："被炸毁的仓库的一角在哪？"
路由决策：locate_feature(target_description="被炸毁的仓库的一角")

用户指令："找到植被变化最剧烈的交界线"
路由决策：locate_feature(target_description="植被变化最剧烈的交界线")
```

## 输出格式说明

### center 模式（默认）
返回单个中心点坐标：
```json
{
  "coordinates": [1234, 5678],
  "confidence": 0.95
}
```

### multiple 模式
返回多个关键点坐标：
```json
{
  "coordinates": [
    [1234, 5678],
    [1250, 5700],
    [1270, 5725]
  ],
  "confidence": [0.92, 0.88, 0.85]
}
```

### heatmap 模式
返回热力图坐标数组：
```json
{
  "heatmap": [[0.1, 0.2, ...], ...],
  "peak_coordinates": [1234, 5678]
}
```

## 性能注意事项
- Molmo2 为 8B 模型，显存占用约 8GB
- [Innovation 1] 需要通过 setup/teardown 管理显存生命周期
- 对于大批量定位任务，可考虑并行调用（需在车道队列中调度）
- 精确的 target_description 是保证定位质量的关键
