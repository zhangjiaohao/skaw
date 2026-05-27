# 目标分割工具

使用 SAM3 对固定提示词 `["ship", "airplane"]` 生成目标分割结果和候选框，输出可供后续工具读取的 `segments`。

```json
{
  "name": "segmenter",
  "display_name": "目标分割工具",
  "description": "对船只和飞机进行像素级语义分割，输出候选区域、框和可视化图。",
  "when_to_use": ["需要船只/飞机mask", "需要精细目标轮廓", "需要用分割验证检测结果"],
  "parameters": {"type": "object", "required": ["image"], "properties": {"image": {"type": "string", "description": "本地图像路径，通常为$input或$image_cropper.artifacts[0].path"}}},
  "returns": {"type": "object", "properties": {"ok": {"type": "boolean"}, "tool": {"type": "string"}, "type": {"type": "string", "const": "segmentation"}, "data": {"type": "object", "properties": {"prompts": {"type": "array"}, "display_only": {"type": "boolean", "const": false}, "segments": {"type": "array", "description": "包含class/confidence/box/center"}}}, "artifacts": {"type": "array", "description": "分割可视化图"}, "text": {"type": "string"}}},
  "execution": {"callable": "skills.segmenter.tool:run", "input_schema": {"image": "string"}, "output_schema": {"ok": "boolean", "type": "segmentation", "data": "object", "artifacts": "array", "text": "string"}}
}
```
