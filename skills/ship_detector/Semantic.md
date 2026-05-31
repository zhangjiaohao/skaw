# 船只检测工具

使用 SAM3 对固定提示词 `['ship']` 做文本驱动的船只目标检测与分割，输出船只候选区域和可视化图。该工具用于在裁剪后的港口局部图中直接定位船只目标，后续船只运动状态识别工具可结合这些船只框分析尾迹和动向。

```json
{
  "name": "ship_detector",
  "display_name": "船只检测工具",
  "description": "使用SAM3和提示词ship对图像中的船只目标做检测与分割，输出船只候选框、置信度和可视化图。",
  "when_to_use": ["需要检测图像中的船只", "已裁剪到港口或海域局部图", "后续需要分析船只运动状态", "需要展示船只检测与分割效果"],
  "parameters": {
    "type": "object",
    "required": ["image"],
    "properties": {
      "image": {"type": "string", "description": "本地图像路径；大图局部任务通常使用$image_cropper.artifacts[0].path"}
    }
  },
  "returns": {
    "type": "object",
    "properties": {
      "ok": {"type": "boolean"},
      "tool": {"type": "string"},
      "type": {"type": "string", "const": "segmentation"},
      "data": {
        "type": "object",
        "properties": {
          "prompts": {"type": "array", "description": "固定为['ship']"},
          "display_only": {"type": "boolean", "const": false},
          "ships": {"type": "array", "description": "船只候选区域，包含class/confidence/box/center"},
          "segments": {"type": "array", "description": "同ships，用于通用分割可视化兼容"}
        }
      },
      "artifacts": {"type": "array", "description": "船只检测与分割可视化图"},
      "text": {"type": "string"}
    }
  },
  "execution": {
    "callable": "skills.ship_detector.tool:run",
    "input_schema": {"image": "string"},
    "output_schema": {"ok": "boolean", "type": "segmentation", "data": "object", "artifacts": "array", "text": "string"}
  }
}
```
