# 情报生成工具

使用 router/VLM 生成最终中文情报产出。该工具会先用 VLM 理解目标图像，再结合用户问题和前序工具的文字输出，以军事参谋军官口吻形成面向指挥汇报的情报结果。普通图默认读取原图；大图任务应读取裁剪后的局部图。有文字输出的工具结果应作为 inputs 汇入；只有图像产物、没有文字输出的工具不需要写入 inputs；若没有可用文字输出，inputs 可为空字符串。

```json
{
  "name": "intelligence_generation",
  "display_name": "情报生成工具",
  "description": "先用router/VLM理解目标图像，再结合用户问题和前序工具文字输出，生成参谋军官口吻的中文情报产出。",
  "when_to_use": ["工具链分析完成后", "需要最终文字情报", "需要面向指挥汇报输出", "需要整合检测/分割/理解结果", "作为工具链最后一步"],
  "parameters": {
    "type": "object",
    "required": ["image", "inputs", "prompt"],
    "properties": {
      "image": {"type": "string", "description": "要读取的图像路径；普通任务用$input，大图局部任务用$image_cropper.artifacts[0].path"},
      "inputs": {"type": "string", "description": "前序工具文字输出，通常使用$text_context；只包含有文字输出的工具结果；没有文字输出时可为空字符串"},
      "prompt": {"type": "string", "description": "用户原始问题或任务要求，必须传入以约束最终情报重点"},
      "format": {"type": "string", "default": "中文军事情报通报"},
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
          "user_prompt": {"type": "string"},
          "image_understanding": {"type": "string"},
          "report": {"type": "string"}
        }
      },
      "artifacts": {"type": "array"},
      "text": {"type": "string", "description": "最终中文情报产出；不得包含可信度、限制条件、免责声明等章节"}
    }
  },
  "execution": {
    "callable": "skills.intelligence_generation.tool:run",
    "input_schema": {"image": "string", "inputs": "string", "prompt": "string", "format": "string?", "max_tokens": "integer?", "temperature": "number?"},
    "output_schema": {"ok": "boolean", "type": "intelligence", "data": "object", "artifacts": "array", "text": "string"}
  }
}
```
