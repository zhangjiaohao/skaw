# 目标分割工具

对检测框、点或文本提示目标生成像素级掩码。

```json
{
  "name": "segmenter",
  "display_name": "目标分割工具",
  "description": "对目标或区域进行像素级分割，输出 mask 或轮廓。",
  "when_to_use": ["需要海陆/岛屿 mask", "需要精细目标轮廓", "需要验证检测框是否落在陆地或水域"],
  "parameters": {"type": "object", "required": ["image_path"], "properties": {"image_path": {"type": "string"}, "box": {"type": "array"}, "text_prompt": {"type": "string"}}},
  "returns": {"type": "object", "properties": {"masks": {"type": "array"}}},
  "execution": {"command": null, "input_schema": {"image_path": "string"}, "output_schema": {"masks": "array"}}
}
```
