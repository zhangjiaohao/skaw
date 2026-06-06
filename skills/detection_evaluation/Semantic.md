# 检测评估工具

继承 `ship_detector` 的船只候选结果，并使用 SAM3 固定提示词 `["island"]` 只额外分割岛屿掩码。该工具用于验证船只检测结果：落在 island 掩码内的船只视为异常候选并剔除，不在 island 内的船只作为可信水面船只传递给后续情报生成。

```json
{
  "name": "detection_evaluation",
  "display_name": "检测评估工具",
  "description": "继承ship_detector的船只候选，只额外运行island分割掩码，剔除落在岛屿区域内的不合理船只，只输出可信水面船只。",
  "when_to_use": ["需要验证船只检测结果是否落在不合理地物上", "需要排除岛屿内误检船只", "船只检测工具已有输出后进行检测评估"],
  "parameters": {"type": "object", "required": ["image"], "properties": {"image": {"type": "string", "description": "本地图像路径；通常为图像切割工具输出的局部图"}}},
  "returns": {"type": "object", "properties": {"ok": {"type": "boolean"}, "tool": {"type": "string"}, "type": {"type": "string", "const": "evaluation"}, "data": {"type": "object", "properties": {"ships": {"type": "array"}, "valid_ships": {"type": "array"}, "invalid_ships": {"type": "array"}, "islands": {"type": "array"}}}, "artifacts": {"type": "array", "description": "检测评估可视化图"}, "text": {"type": "string"}}},
  "execution": {"callable": "skills.detection_evaluation.tool:run", "input_schema": {"image": "string"}, "output_schema": {"ok": "boolean", "type": "evaluation", "data": "object", "artifacts": "array", "text": "string"}}
}
```
