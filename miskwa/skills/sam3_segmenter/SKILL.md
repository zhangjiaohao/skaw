---
name: 图像分割工具
description: 图像分割工具，像素级分割，显存占用大，OOM时需降级
version: 1.0.0
tools:
  - name: segment_by_point
    description: |
      图像分割工具，基于点提示的像素级分割，提取目标轮廓。
      适用于已知目标位置时的精确轮廓提取。
      [显存警告] 显存占用大（约8GB），在显存紧张时可能OOM。
      [联动] 通常由轻量检测工具或开放检测工具提供点位坐标
    parameters:
      type: object
      properties:
        point_coordinates:
          type: string
          description: 点位坐标，格式为"x,y"或"from:前置工具输出"
        label:
          type: integer
          default: 1
          description: 点标签，1=前景点，0=背景点
      required: ["point_coordinates"]
    keywords:
      - 分割
      - 轮廓
      - 提取
      - 高亮
      - 掩码

  - name: segment_by_box
    description: |
      图像分割工具，基于框提示的像素级分割，提取目标轮廓。
      适用于已知目标边界框时的精确轮廓提取。
      [显存警告] 显存占用大（约8GB），在显存紧张时可能OOM。
      [联动] 通常由轻量检测工具提供边界框坐标
    parameters:
      type: object
      properties:
        box_coordinates:
          type: string
          description: 边界框坐标，格式为"x1,y1,x2,y2"或"from:前置工具输出"
      required: ["box_coordinates"]
    keywords:
      - 分割
      - 轮廓
      - 框选
      - 掩码
---

# 图像分割工具

## 能力域
像素级分割，提供目标的精确轮廓掩码。

## OOM降级策略
当图像分割工具因显存不足（OOM）失败时，必须执行降级：

1. **放弃分割步骤**：不再调用图像分割工具
2. **依赖检测框坐标**：仅使用轻量检测工具提供的检测框坐标，不提取像素轮廓
3. **补充文字说明**：用图像理解工具生成文字描述替代视觉轮廓

### 降级后的完整流程示例
原流程（正常）：
  图像理解工具 → 轻量检测工具(飞机) → 轻量检测工具(车辆) → 轻量检测工具(船只) → 图像分割工具 → 图像理解工具(汇总简报)

降级后（OOM）：
  图像理解工具 → 轻量检测工具(飞机) → 轻量检测工具(车辆) → 轻量检测工具(船只) → 图像理解工具(汇总简报，用文字替代轮廓)

注意：降级后仍然需要逐类调用轻量检测工具，只是去掉图像分割工具步骤。降级重规划时，必须输出完整的剩余步骤。

## 联动规则
- 检测后分割：轻量检测工具 → 图像分割工具
- 定位后分割：开放检测工具 → 图像分割工具

## 【命名规范（必须遵守）】
在规划步骤、反思说明、联动描述等所有对外输出中，必须使用功能名称，绝对禁止提及底层模型名称：
- 本工具 = "图像分割工具"（禁止写 sam3、sam3_segmenter、segment_anything）
- 轻量检测工具 = "轻量检测工具"（禁止写 rf_detr、rfdetr）
- 图像理解工具 = "图像理解工具"（禁止写 qwen、qwen_vqa、qwen_vla）
- 开放检测工具 = "开放检测工具"（禁止写 molmo2、molmo2_locator）
