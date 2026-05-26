# 关联分析工具

整合前面工具输出，校验空间关系，过滤明显错误结果。

```json
{
  "name": "correlation_analysis",
  "display_name": "关联分析工具",
  "description": "综合图像元数据、检测、分割、运动状态结果，排除不合理目标。",
  "when_to_use": ["多个工具已有输出", "需要排除船只在陆地上的误检", "需要生成可信结果集"],
  "parameters": {"type": "object", "required": ["observations"], "properties": {"observations": {"type": "object"}, "rules": {"type": "array"}}},
  "returns": {"type": "object", "properties": {"validated_findings": {"type": "object"}, "rejected_cases": {"type": "array"}}},
  "execution": {"command": null, "input_schema": {"observations": "object"}, "output_schema": {"validated_findings": "object"}}
}
```
