# 轻量检测工具

快速闭集目标检测工具，适合检测常见军事/港口目标候选框。

```json
{
  "name": "light_detector",
  "display_name": "轻量检测工具",
  "description": "快速检测闭集目标，例如飞机、船、机场、港口。",
  "when_to_use": ["需要快速定位港口候选区域", "需要在局部图上检测船只", "优先使用轻量工具节省算力"],
  "parameters": {"type": "object", "required": ["image_path", "classes"], "properties": {"image_path": {"type": "string"}, "classes": {"type": "array", "items": {"type": "string"}}, "threshold": {"type": "number", "default": 0.5}}},
  "returns": {"type": "object", "properties": {"detections": {"type": "array"}}},
  "execution": {"command": null, "input_schema": {"image_path": "string", "classes": "array"}, "output_schema": {"detections": "array"}}
}
```
