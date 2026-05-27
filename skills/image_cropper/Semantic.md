# 图像切割工具

根据像素框裁剪图像，生成后续局部分析图。输出的裁剪图通过 artifacts 暴露，后续工具使用 `$image_cropper.artifacts[0].path` 引用。

```json
{
  "name": "image_cropper",
  "display_name": "图像切割工具",
  "description": "把大图裁剪成局部图，降低后续检测和理解成本。",
  "when_to_use": ["原图过大", "已定位关注区域", "后续工具只能处理局部图", "需要从方位区域或检测框生成局部图"],
  "parameters": {
    "type": "object",
    "required": ["image", "box"],
    "properties": {
      "image": {"type": "string", "description": "本地图像路径，原图通常为$input，局部图可引用上游artifact"},
      "box": {"type": "array", "description": "像素框[x1,y1,x2,y2]，可引用$image_info_analyzer.data.regions.southwest等"},
      "output": {"type": "string", "description": "可选输出路径"}
    }
  },
  "returns": {
    "type": "object",
    "properties": {
      "ok": {"type": "boolean"},
      "tool": {"type": "string"},
      "type": {"type": "string", "const": "image"},
      "data": {
        "type": "object",
        "properties": {
          "source_image": {"type": "string"},
          "crop_box": {"type": "array"},
          "width": {"type": "integer"},
          "height": {"type": "integer"}
        }
      },
      "artifacts": {"type": "array", "description": "包含裁剪图路径，path字段可被后续工具引用"},
      "text": {"type": "string"}
    }
  },
  "execution": {
    "callable": "skills.image_cropper.tool:run",
    "input_schema": {"image": "string", "box": "array", "output": "string?"},
    "output_schema": {"ok": "boolean", "type": "image", "data": "object", "artifacts": "array", "text": "string"}
  }
}
```
