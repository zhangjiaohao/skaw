# 开放世界语义检测工具

根据文本提示发现开放类别目标，适合闭集检测无法覆盖的目标或语义区域。

```json
{
  "name": "open_world_semantic_detector",
  "display_name": "开放世界语义检测工具",
  "description": "按文本提示检测开放类别目标或区域。",
  "when_to_use": ["目标类别不在轻量检测工具闭集中", "需要检测海洋、岛屿、尾迹等语义目标", "轻量检测失败后 fallback"],
  "parameters": {"type": "object", "required": ["image_path", "text_prompt"], "properties": {"image_path": {"type": "string"}, "text_prompt": {"type": "string"}}},
  "returns": {"type": "object", "properties": {"regions": {"type": "array"}}},
  "execution": {"command": null, "input_schema": {"image_path": "string", "text_prompt": "string"}, "output_schema": {"regions": "array"}}
}
```
