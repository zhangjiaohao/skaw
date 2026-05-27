# 情报生成工具

把关联分析后的可信结果转写为中文情报文本。

```json
{
  "name": "intelligence_generation",
  "display_name": "情报生成工具",
  "description": "生成面向汇报的中文情报结论、可信度说明和限制条件。",
  "when_to_use": ["关联分析完成后", "需要最终文字情报", "需要面向汇报展示"],
  "parameters": {"type": "object", "required": ["validated_findings"], "properties": {"validated_findings": {"type": "object"}, "style": {"type": "string", "default": "brief"}}},
  "returns": {"type": "object", "properties": {"report": {"type": "string"}}},
  "execution": {"command": null, "input_schema": {"validated_findings": "object"}, "output_schema": {"report": "string"}}
}
```
