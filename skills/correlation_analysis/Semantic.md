# 关联分析工具

展示用 SAM3 语义分割工具，固定提示词为 `["ship in sea"]`。当前版本只展示语义分割结果，不输出检测框，不参与后续逻辑推理。

```json
{
  "name": "correlation_analysis",
  "display_name": "关联分析工具",
  "description": "展示ship in sea语义分割结果；当前不承担真实关联推理。",
  "when_to_use": ["需要展示船只与海域关系", "需要演示关联分析步骤", "多个工具已有输出后展示辅助结果"],
  "parameters": {"type": "object", "required": ["image"], "properties": {"image": {"type": "string", "description": "本地图像路径；缺省时executor上下文中的$input可作为后备"}}},
  "returns": {"type": "object", "properties": {"ok": {"type": "boolean"}, "tool": {"type": "string"}, "type": {"type": "string", "const": "segmentation"}, "data": {"type": "object", "properties": {"prompts": {"type": "array"}, "display_only": {"type": "boolean", "const": true}, "segments": {"type": "array"}}}, "artifacts": {"type": "array", "description": "分割可视化图"}, "text": {"type": "string"}}},
  "execution": {"callable": "skills.correlation_analysis.tool:run", "input_schema": {"image": "string"}, "output_schema": {"ok": "boolean", "type": "segmentation", "data": "object", "artifacts": "array", "text": "string"}}
}
```
