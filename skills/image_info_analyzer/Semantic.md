# 图像信息分析工具

读取图像尺寸、格式、像素规模、EXIF/GPS 和常用区域框，为后续工具选择与裁剪提供结构化事实。

```json
{
  "name": "image_info_analyzer",
  "display_name": "图像信息分析工具",
  "description": "分析图像基础元数据，包括分辨率、格式、像素规模、EXIF/GPS信息，并生成全图、四象限和中心区域像素框。",
  "when_to_use": ["任务刚开始且缺少图像尺寸信息", "需要判断是否为大图", "需要确定是否有经纬度", "需要把方位描述转换为像素区域"],
  "parameters": {
    "type": "object",
    "required": ["image"],
    "properties": {
      "image": {"type": "string", "description": "本地图像路径，通常为$input"}
    }
  },
  "returns": {
    "type": "object",
    "properties": {
      "ok": {"type": "boolean"},
      "tool": {"type": "string"},
      "type": {"type": "string", "const": "metadata"},
      "data": {
        "type": "object",
        "properties": {
          "width": {"type": "integer"},
          "height": {"type": "integer"},
          "format": {"type": "string"},
          "exif": {"type": "object"},
          "regions": {"type": "object", "description": "full/southwest/southeast/northwest/northeast/center像素框"}
        }
      },
      "artifacts": {"type": "array"},
      "text": {"type": "string"}
    }
  },
  "execution": {
    "callable": "skills.image_info_analyzer.tool:run",
    "input_schema": {"image": "string"},
    "output_schema": {"ok": "boolean", "type": "metadata", "data": "object", "artifacts": "array", "text": "string"}
  }
}
```
