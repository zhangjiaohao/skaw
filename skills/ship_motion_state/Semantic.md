# 船只运动状态识别工具

通过船只尾迹、船体方向、周边水纹等线索判断船只运动状态。

```json
{
  "name": "ship_motion_state",
  "display_name": "船只运动状态识别工具",
  "description": "分析局部图中的船只尾迹和方向，判断船只是否运动及大致动向。",
  "when_to_use": ["任务询问船只动向", "已经得到船只检测结果", "需要分析 ship wake"],
  "parameters": {"type": "object", "required": ["image_path"], "properties": {"image_path": {"type": "string"}, "ship_detections": {"type": "array"}}},
  "returns": {"type": "object", "properties": {"motion_states": {"type": "array"}}},
  "execution": {"command": null, "input_schema": {"image_path": "string", "ship_detections": "array"}, "output_schema": {"motion_states": "array"}}
}
```
