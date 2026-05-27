# 轻量港口检测工具

使用启动期模型池中的 YOLO26 模型快速检测港口目标，只输出 harbor 类别的框、置信度和可视化图。

```json
{
  "name": "light_harbor_detector",
  "display_name": "轻量港口检测工具",
  "description": "快速检测港口目标，用于港口候选区域定位和后续裁剪区域选择。",
  "when_to_use": ["需要快速定位港口候选区域", "任务关注港口附近区域", "需要为图像切割工具提供港口位置依据"],
  "parameters": {
    "type": "object",
    "required": ["image"],
    "properties": {
      "image": {"type": "string", "description": "本地图像路径，通常为$input或上游裁剪图artifact"},
      "threshold": {"type": "number", "default": 0.5}
    }
  },
  "returns": {
    "type": "object",
    "properties": {
      "ok": {"type": "boolean"},
      "tool": {"type": "string"},
      "type": {"type": "string", "const": "detections"},
      "data": {
        "type": "object",
        "properties": {
          "classes": {"type": "array"},
          "threshold": {"type": "number"},
          "detections": {"type": "array", "description": "harbor检测框、中心点和置信度，按置信度降序"}
        }
      },
      "artifacts": {"type": "array", "description": "检测可视化图"},
      "text": {"type": "string"}
    }
  },
  "execution": {
    "callable": "skills.light_harbor_detector.tool:run",
    "input_schema": {"image": "string", "threshold": "number?"},
    "output_schema": {"ok": "boolean", "type": "detections", "data": "object", "artifacts": "array", "text": "string"}
  }
}
```
