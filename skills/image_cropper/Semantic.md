# 图像切割工具

把大图中的关注区域裁剪成固定 1024x1024 局部图，生成后续分析图。输出的裁剪图通过 artifacts 暴露，后续工具使用 `$image_cropper.artifacts[0].path` 引用。

关键规则：
- 当 `image_info_analyzer` 判断原图尺寸过大，且用户任务包含方位要求时，必须先裁剪局部图，再让后续检测、分割、运动分析、检测评估和情报生成使用裁剪图。
- 裁剪输出默认固定为 1024x1024，可通过 `crop_size` 调整，但演示流程默认保持 1024。
- 如果图像没有经纬度/GPS 信息，按图像像素坐标解释方位：左下角为西南，右下角为东南，左上角为西北，右上角为东北。
- 当传入 `$image_info_analyzer.data.regions.southwest` 这类方位区域时，不裁整个象限，而是在对应角落裁固定 1024x1024；西南区域对应左下角 1024x1024。
- 当上游已有 `light_harbor_detector` 港口检测结果，且未显式传入 `box` 时，工具会自动选择最西南角港口作为关注目标，并裁出包含该港口的 1024x1024 局部图。
- 以“侦察西南角港口附近船只动向”为例：图像信息分析确认大图且无经纬度后，轻量港口检测先在原图定位港口，图像切割工具应裁出西南角港口附近的 1024x1024 局部图；后续所有工具都应使用 `$image_cropper.artifacts[0].path`。

```json
{
  "name": "image_cropper",
  "display_name": "图像切割工具",
  "description": "把大图中的方位区域或检测目标裁剪为固定1024x1024局部图，降低后续检测、分割和理解成本。",
  "when_to_use": ["原图过大", "已定位关注区域", "需要按用户方位要求裁剪", "后续工具只能或更适合处理局部图", "需要从方位区域或检测框生成局部图"],
  "parameters": {
    "type": "object",
    "required": ["image"],
    "properties": {
      "image": {"type": "string", "description": "本地图像路径；大图裁剪通常使用$input"},
      "box": {"type": "array", "description": "可选关注框[x1,y1,x2,y2]；可引用$image_info_analyzer.data.regions.southwest或检测框。传入方位区域时输出仍为固定1024x1024。"},
      "direction": {"type": "string", "description": "可选方位：southwest/southeast/northwest/northeast/center；无GPS时southwest表示左下角。"},
      "crop_size": {"type": "integer", "description": "可选裁剪尺寸，默认1024，输出为crop_size x crop_size。"},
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
          "crop_box": {"type": "array", "description": "在源图上的实际裁剪框"},
          "crop_size": {"type": "integer"},
          "width": {"type": "integer"},
          "height": {"type": "integer"},
          "selection_mode": {"type": "string"},
          "padded": {"type": "boolean"}
        }
      },
      "artifacts": {"type": "array", "description": "包含1024x1024裁剪图路径，path字段可被后续工具引用"},
      "text": {"type": "string"}
    }
  },
  "execution": {
    "callable": "skills.image_cropper.tool:run",
    "input_schema": {"image": "string", "box": "array?", "direction": "string?", "crop_size": "integer?", "output": "string?"},
    "output_schema": {"ok": "boolean", "type": "image", "data": "object", "artifacts": "array", "text": "string"}
  }
}
```
