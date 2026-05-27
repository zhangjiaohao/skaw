# 轻量船机检测工具

快速闭集船只/飞机检测工具，适合在局部图或机场/港口相关区域中检测船只和飞机目标。

```json
{
  "name": "light_ship_airplane_detector",
  "display_name": "轻量船机检测工具",
  "description": "快速检测船只和飞机目标，用于局部图精查、船只数量统计和飞机目标定位。",
  "when_to_use": ["需要在局部图上检测船只", "需要检测飞机目标", "目标类别限定为船只或飞机且优先使用轻量工具"],
  "parameters": {
    "type": "object",
    "required": ["image_path", "classes"],
    "properties": {
      "image_path": {"type": "string"},
      "classes": {"type": "array", "items": {"type": "string", "enum": ["船", "飞机"]}},
      "threshold": {"type": "number", "default": 0.5}
    }
  },
  "returns": {
    "type": "object",
    "properties": {
      "detections": {"type": "array", "description": "船只/飞机检测框、置信度和类别"}
    }
  },
  "execution": {
    "command": null,
    "input_schema": {"image_path": "string", "classes": "array", "threshold": "number"},
    "output_schema": {"detections": "array"}
  }
}
```
