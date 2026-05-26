# 图像信息分析工具

读取图像尺寸、格式、像素规模、经纬度/EXIF 等基础信息，为后续工具选择提供事实。

```json
{
  "name": "image_info_analyzer",
  "display_name": "图像信息分析工具",
  "description": "分析图像基础元数据，包括分辨率、格式、像素规模和经纬度信息。",
  "when_to_use": ["任务刚开始且缺少图像尺寸信息", "需要判断是否为大图", "需要确定是否有经纬度"],
  "parameters": {"type": "object", "required": ["image_path"], "properties": {"image_path": {"type": "string"}}},
  "returns": {"type": "object", "properties": {"width": {"type": "integer"}, "height": {"type": "integer"}, "has_geo": {"type": "boolean"}}},
  "execution": {"command": "python skills/image_info_analyzer/analyze_image.py --image {image_path}", "input_schema": {"image_path": "string"}, "output_schema": {"metadata": "object"}}
}
```
