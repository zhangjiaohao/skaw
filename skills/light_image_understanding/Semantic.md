# 轻量图像理解工具

展示用 SAM3 语义分割工具，固定提示词为 `["sea", "island"]`，用于展示海域/岛屿语义结果。该工具不输出检测框，不参与后续逻辑推理。

```json
{
  "name": "light_image_understanding",
  "display_name": "轻量图像理解工具",
  "description": "使用SAM3按固定提示词展示海域和岛屿分割结果。",
  "when_to_use": ["需要展示海域/岛屿语义分割", "图像已经裁剪为局部图", "只需要演示性轻量理解"],
  "parameters": {"type": "object", "required": ["image"], "properties": {"image": {"type": "string", "description": "本地图像路径，通常为$input或上游裁剪图artifact"}}},
  "returns": {"type": "object", "properties": {"ok": {"type": "boolean"}, "tool": {"type": "string"}, "type": {"type": "string", "const": "segmentation"}, "data": {"type": "object", "properties": {"prompts": {"type": "array"}, "display_only": {"type": "boolean", "const": true}, "segments": {"type": "array"}}}, "artifacts": {"type": "array", "description": "分割可视化图"}, "text": {"type": "string"}}},
  "execution": {"callable": "skills.light_image_understanding.tool:run", "input_schema": {"image": "string"}, "output_schema": {"ok": "boolean", "type": "segmentation", "data": "object", "artifacts": "array", "text": "string"}}
}
```
