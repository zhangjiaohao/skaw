# 情报生成工具

使用 router/VLM 统合前序工具的文字输出和图像证据，生成中文情报结论、可信度及限制条件。普通图默认读取原图；大图任务应读取裁剪后的局部图，并注入该局部图相关工具的文字信息。

```json
{
  "name": "intelligence_generation",
  "display_name": "情报生成工具",
  "description": "基于图像和前序工具文字输出生成面向汇报的中文情报结论、可信度说明和限制条件。",
  "when_to_use": ["工具链分析完成后", "需要最终文字情报", "需要面向汇报展示", "需要整合检测/分割/理解结果"],
  "parameters": {
    "type": "object",
    "required": ["image", "inputs"],
    "properties": {
      "image": {"type": "string", "description": "要读取的图像路径；普通任务用$input，大图局部任务用$image_cropper.artifacts[0].path"},
      "inputs": {"type": "string", "description": "前序工具文字输出，通常使用$text_context"},
      "format": {"type": "string", "default": "中文情报结论、可信度及限制条件"},
      "max_tokens": {"type": "integer", "default": 2048},
      "temperature": {"type": "number", "default": 0.2}
    }
  },
  "returns": {
    "type": "object",
    "properties": {
      "ok": {"type": "boolean"},
      "tool": {"type": "string"},
      "type": {"type": "string", "const": "intelligence"},
      "data": {
        "type": "object",
        "properties": {
          "image": {"type": "string"},
          "input_summary": {"type": "string"},
          "output_format": {"type": "string"},
          "report": {"type": "string"}
        }
      },
      "artifacts": {"type": "array"},
      "text": {"type": "string", "description": "最终中文情报产出"}
    }
  },
  "execution": {
    "callable": "skills.intelligence_generation.tool:run",
    "input_schema": {"image": "string", "inputs": "string", "format": "string?", "max_tokens": "integer?", "temperature": "number?"},
    "output_schema": {"ok": "boolean", "type": "intelligence", "data": "object", "artifacts": "array", "text": "string"}
  }
}
```
