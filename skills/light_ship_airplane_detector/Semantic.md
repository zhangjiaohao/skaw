# 轻量船机检测工具

使用启动期模型池中的 YOLO26 模型快速检测船只和飞机目标，只输出 ship 和 airplane 类别的框、置信度和可视化图。

```json
{
  "name": "light_ship_airplane_detector",
  "display_name": "轻量船机检测工具",
  "description": "快速检测船只和飞机目标，用于局部图精查、船只数量统计和飞机目标定位。",
  "when_to_use": ["需要在局部图上检测船只", "需要检测飞机目标", "目标类别限定为船只或飞机且优先使用轻量工具"],
  "parameters": {
    "type": "object",
    "required": ["image"],
    "properties": {
      "image": {"type": "string", "description": "本地图像路径，通常为$input或$image_cropper.artifacts[0].path"},
      "classes": {"type": "array", "items": {"type": "string", "enum": ["ship", "airplane", "船", "飞机"]}, "description": "可选，默认检测ship和airplane"},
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
          "detections": {"type": "array", "description": "ship/airplane检测框、中心点和置信度，按置信度降序"}
        }
      },
      "artifacts": {"type": "array", "description": "检测可视化图"},
      "text": {"type": "string"}
    }
  },
  "execution": {
    "callable": "skills.light_ship_airplane_detector.tool:run",
    "input_schema": {"image": "string", "classes": "array?", "threshold": "number?"},
    "output_schema": {"ok": "boolean", "type": "detections", "data": "object", "artifacts": "array", "text": "string"}
  }
}
```
