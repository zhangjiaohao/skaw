# 开放世界语义检测工具

使用 SAM3 根据任务给定文本提示发现开放类别目标或语义区域，提示词由 router 传入。

```json
{
  "name": "open_world_semantic_detector",
  "display_name": "开放世界语义检测工具",
  "description": "按文本提示检测/分割开放类别目标或区域。",
  "when_to_use": ["目标类别不在轻量检测工具闭集中", "需要检测海洋、岛屿、尾迹等语义目标", "轻量检测失败后fallback"],
  "parameters": {"type": "object", "required": ["image", "prompts"], "properties": {"image": {"type": "string", "description": "本地图像路径，通常为$input或上游裁剪图artifact"}, "prompts": {"type": "array", "items": {"type": "string"}, "description": "开放世界文本提示词，如pier/crane/oil tank"}}},
  "returns": {"type": "object", "properties": {"ok": {"type": "boolean"}, "tool": {"type": "string"}, "type": {"type": "string", "const": "segmentation"}, "data": {"type": "object", "properties": {"prompts": {"type": "array"}, "display_only": {"type": "boolean", "const": false}, "segments": {"type": "array", "description": "包含class/confidence/box/center"}}}, "artifacts": {"type": "array", "description": "开放世界分割可视化图"}, "text": {"type": "string"}}},
  "execution": {"callable": "skills.open_world_semantic_detector.tool:run", "input_schema": {"image": "string", "prompts": "array"}, "output_schema": {"ok": "boolean", "type": "segmentation", "data": "object", "artifacts": "array", "text": "string"}}
}
```
