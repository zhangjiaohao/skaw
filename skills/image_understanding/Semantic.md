# 图像理解工具

用于对图像进行开放式视觉问答、描述和综合语义理解。适合常规分辨率图像或裁剪后的局部图。

```json
{
  "name": "image_understanding",
  "display_name": "图像理解工具",
  "description": "调用图文大模型理解图像内容，回答开放式问题或生成描述。",
  "when_to_use": [
    "需要描述图像整体内容",
    "需要对裁剪后的局部图进行语义理解",
    "需要在检测/分割结果后做综合解释"
  ],
  "parameters": {
    "type": "object",
    "required": ["image_path", "prompt"],
    "properties": {
      "image_path": {"type": "string", "description": "本地图像路径"},
      "prompt": {"type": "string", "description": "给图文模型的问题"}
    }
  },
  "returns": {
    "type": "object",
    "properties": {
      "text": {"type": "string", "description": "模型生成的中文图像理解结果"}
    }
  },
  "execution": {
    "command": "python skills/image_understanding/describe_image.py --image {image_path} --prompt {prompt}",
    "input_schema": {"image_path": "string", "prompt": "string"},
    "output_schema": {"text": "string"}
  }
}
```
