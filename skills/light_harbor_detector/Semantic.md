# 轻量港口检测工具

快速闭集港口检测工具，适合在原图或粗定位阶段寻找港口候选区域。

```json
{
  "name": "light_harbor_detector",
  "display_name": "轻量港口检测工具",
  "description": "快速检测港口目标，用于港口候选区域定位和后续裁剪区域选择。",
  "when_to_use": ["需要快速定位港口候选区域", "任务关注港口附近区域", "需要为图像切割工具提供港口位置依据"],
  "parameters": {
    "type": "object",
    "required": ["image_path"],
    "properties": {
      "image_path": {"type": "string"},
      "threshold": {"type": "number", "default": 0.5}
    }
  },
  "returns": {
    "type": "object",
    "properties": {
      "detections": {"type": "array", "description": "港口检测框、置信度和类别"}
    }
  },
  "execution": {
    "command": null,
    "input_schema": {"image_path": "string", "threshold": "number"},
    "output_schema": {"detections": "array"}
  }
}
```
