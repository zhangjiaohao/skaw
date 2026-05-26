# 轻量图像理解工具

用于低成本地理解局部图或低复杂度场景，不承担大图全局细节分析。

```json
{
  "name": "light_image_understanding",
  "display_name": "轻量图像理解工具",
  "description": "对小图或局部区域做快速视觉语义判断。",
  "when_to_use": ["图像已经裁剪为局部图", "只需要粗略场景判断", "需要节省算力"],
  "parameters": {"type": "object", "required": ["image_path", "prompt"], "properties": {"image_path": {"type": "string"}, "prompt": {"type": "string"}}},
  "returns": {"type": "object", "properties": {"text": {"type": "string"}}},
  "execution": {"command": null, "input_schema": {"image_path": "string", "prompt": "string"}, "output_schema": {"text": "string"}}
}
```
