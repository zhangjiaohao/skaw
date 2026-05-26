# 图像切割工具

根据像素框、经纬度范围或任务方位裁剪大图，生成后续局部分析图。

```json
{
  "name": "image_cropper",
  "display_name": "图像切割工具",
  "description": "把大图裁剪成局部图，降低后续检测和理解成本。",
  "when_to_use": ["原图过大", "已定位关注区域", "后续工具只能处理局部图"],
  "parameters": {"type": "object", "required": ["image_path", "crop_box"], "properties": {"image_path": {"type": "string"}, "crop_box": {"type": "array"}, "output_path": {"type": "string"}}},
  "returns": {"type": "object", "properties": {"clip_path": {"type": "string"}, "crop_box": {"type": "array"}}},
  "execution": {"command": null, "input_schema": {"image_path": "string", "crop_box": "array"}, "output_schema": {"clip_path": "string"}}
}
```
