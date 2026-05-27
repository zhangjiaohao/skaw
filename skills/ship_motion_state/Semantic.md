# 船只运动状态识别工具

使用 SAM3 对固定提示词 `["ship wake"]` 分割船只尾迹，必须输出尾迹位置框 `wakes[].box`，供后续判断船只航向。

```json
{
  "name": "ship_motion_state",
  "display_name": "船只运动状态识别工具",
  "description": "分析局部图中的船只尾迹位置，输出尾迹候选框和可视化图。",
  "when_to_use": ["任务询问船只动向", "已经得到船只检测结果", "需要分析ship wake"],
  "parameters": {"type": "object", "required": ["image"], "properties": {"image": {"type": "string", "description": "本地图像路径，通常为$image_cropper.artifacts[0].path"}, "ship_detections": {"type": "array", "description": "可选，上游船只检测框"}}},
  "returns": {"type": "object", "properties": {"ok": {"type": "boolean"}, "tool": {"type": "string"}, "type": {"type": "string", "const": "segmentation"}, "data": {"type": "object", "properties": {"prompts": {"type": "array"}, "display_only": {"type": "boolean", "const": false}, "wakes": {"type": "array", "description": "尾迹候选区域，包含confidence/box/center"}}}, "artifacts": {"type": "array", "description": "尾迹分割可视化图"}, "text": {"type": "string"}}},
  "execution": {"callable": "skills.ship_motion_state.tool:run", "input_schema": {"image": "string", "ship_detections": "array?"}, "output_schema": {"ok": "boolean", "type": "segmentation", "data": "object", "artifacts": "array", "text": "string"}}
}
```
