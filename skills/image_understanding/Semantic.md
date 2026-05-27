# 图像理解工具

使用 router/VLM 对图像进行开放式视觉问答、描述和综合语义理解。适合常规分辨率图像或裁剪后的局部图；当用户问题无法可靠拆解为工具链时，可直接把用户问题作为 prompt 输入本工具。

```json
{
  "name": "image_understanding",
  "display_name": "图像理解工具",
  "description": "调用 router/VLM 理解图像内容，回答开放式问题或生成描述。",
  "when_to_use": [
    "用户问题无法可靠拆解为检测/分割/裁剪工具链",
    "需要描述图像整体内容",
    "需要对裁剪后的局部图进行语义理解",
    "需要在检测/分割结果后做综合解释"
  ],
  "parameters": {
    "type": "object",
    "required": ["image", "prompt"],
    "properties": {
      "image": {"type": "string", "description": "本地图像路径，通常为$input或$image_cropper.artifacts[0].path"},
      "prompt": {"type": "string", "description": "给router/VLM的问题，可直接使用用户问题或子问题"},
      "max_tokens": {"type": "integer", "default": 2048},
      "temperature": {"type": "number", "default": 0.2}
    }
  },
  "returns": {
    "type": "object",
    "properties": {
      "ok": {"type": "boolean"},
      "tool": {"type": "string"},
      "type": {"type": "string", "const": "text"},
      "data": {
        "type": "object",
        "properties": {
          "image": {"type": "string"},
          "prompt": {"type": "string"},
          "answer": {"type": "string"}
        }
      },
      "artifacts": {"type": "array"},
      "text": {"type": "string", "description": "模型生成的中文图像理解结果，自动进入$text_context"}
    }
  },
  "execution": {
    "callable": "skills.image_understanding.tool:run",
    "input_schema": {"image": "string", "prompt": "string", "max_tokens": "integer?", "temperature": "number?"},
    "output_schema": {"ok": "boolean", "type": "text", "data": "object", "artifacts": "array", "text": "string"}
  }
}
```
