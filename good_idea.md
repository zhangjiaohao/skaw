# good idea

这轮 skaw 工具化改造中，比较值得保留和继续贯彻的设计点如下。

## 1. 统一工具调用 JSON

当前采用：

```json
{
  "c": [
    ["tool_name", {"image": "$input"}],
    ["next_tool", {"image": "$previous_tool.artifacts[0].path"}]
  ]
}
```

这个格式比较好，因为：

- 字段少，router 输出成本低。
- 顺序明确，executor 可以直接按列表执行。
- 每一步把工具名和参数绑定在一起，不容易出现 `tool_sequence` 和 `steps` 错位。
- 既支持英文工具名，也能通过映射兼容中文工具名。

## 2. 统一工具返回结构

所有工具统一返回：

```json
{
  "ok": true,
  "tool": "tool_name",
  "type": "metadata | image | detections | segmentation | text | intelligence",
  "data": {},
  "artifacts": [],
  "text": "",
  "error": null
}
```

这个设计是目前最关键的稳定点：

- `data` 给机器读，放坐标、类别、置信度、尺寸、EXIF、分割框等结构化内容。
- `artifacts` 给后续工具读文件产物，比如裁剪图、检测可视化图、分割可视化图。
- `text` 给情报生成工具读，也会汇入 `$text_context`。
- `error` 统一承载错误，不让异常直接打断上层逻辑。

这样以后新增工具时，只要遵守这个协议，就能自然接入 executor。

## 3. 统一引用机制

executor 支持：

```text
$input
$text_context
$tool.data.xxx
$tool.artifacts[0].path
```

这个机制让工具之间真正能互相读结果，例如：

```json
["image_cropper", {"image": "$input", "box": "$light_harbor_detector.data.detections[0].box"}]
```

优点是：

- router 不需要写自然语言解释“使用上一步结果”。
- Python 代码可以稳定解析引用。
- 图像产物和结构化结果都能被后续工具读取。
- 大流程串联时不会依赖模糊文本匹配。

## 4. 输入字段尽量收敛为 `image`

多数图像工具统一使用：

```json
{"image": "$input"}
```

或者：

```json
{"image": "$image_cropper.artifacts[0].path"}
```

这个点很好，因为它避免了 `image_path`、`crop_image`、`local_image`、`full_image` 等字段混用。后续 router 只需要判断用原图还是裁剪图，不需要记每个工具不同的图像字段名。

## 5. 工具实现从 CLI 转向 Python callable

每个工具都实现：

```python
def run(args, context, models) -> dict:
    ...
```

这比每次 shell 调脚本更适合现在的架构：

- executor 可以直接 import 调用。
- 模型池可以复用已加载模型。
- 返回值直接是 Python dict，不需要频繁解析 stdout。
- 仍然可以后续补 CLI，但主路径更稳。

## 6. 模型池集中管理重模型

YOLO、SAM3、router/VLM 都通过 `ModelPool` 管理：

- YOLO 不需要每次工具调用都重新加载。
- SAM3 predictor 不需要每个工具重复初始化。
- router/VLM 通过统一 `RouterClient` 访问。

这个设计对后续性能很重要，尤其是 SAM3 和 YOLO 这种重模型。如果每个工具都自己加载模型，大流程会非常慢，也更容易显存抖动。

## 7. 本地 router 请求禁用环境代理

`RouterClient` 使用 `requests.Session()` 并设置：

```python
session.trust_env = False
```

这是一个实际踩坑后保留下来的好设计。因为当前环境里可能存在 `http_proxy`，如果 requests 继承代理，访问 `127.0.0.1:8000` 可能被转发到代理端口并返回 502。禁用环境代理后，本地 router/VLM 请求行为更稳定。

## 8. display-only 工具显式标记

`light_image_understanding` 和 `correlation_analysis` 当前只是展示用，因此输出里标记：

```json
"display_only": true
```

这个设计很好，因为它明确告诉后续流程：

- 这些结果可以展示。
- 不应该作为关键逻辑判断依据。
- 不会误导情报生成或关联分析把展示结果当成硬证据。

## 9. 裁剪图作为标准 artifact 传递

`image_cropper` 输出：

```json
"artifacts": [
  {
    "kind": "image",
    "role": "crop",
    "path": "outputs/crops/xxx.jpg",
    "mime": "image/jpeg"
  }
]
```

这个很好，因为裁剪图不是塞进 `data` 里的普通字段，而是作为标准产物暴露。后续任何工具都可以统一用：

```text
$image_cropper.artifacts[0].path
```

这为大图局部分析提供了稳定接口。

## 10. 结构化结果和文字结果并存

检测/分割工具不仅输出结构化框，也输出一句简短 `text` 摘要。例如：

```text
检测到5个港口目标。最高置信度0.4271。
```

这个设计适合情报生成：

- 结构化结果给程序继续算。
- 简短文字进入 `$text_context` 给 VLM 读。
- 不需要让情报生成工具理解所有复杂 JSON。

## 11. 小步闭环验证方式是对的

这次改造按阶段推进：

1. `image_info_analyzer -> image_cropper`
2. YOLO 检测工具
3. router/VLM 工具
4. SAM3/展示类工具
5. 全工具小测试

这个节奏比较稳。每一层都先形成可执行闭环，再进入下一层，避免把 executor、模型池、工具实现、语义文件和大流程一次性混在一起调。

## 12. `Semantic.md` 和 `tool.py` 保持同步

每个工具目录下：

- `Semantic.md` 给 router 读，说明什么时候用、需要什么输入、会返回什么。
- `tool.py` 给 executor 调，执行真实工具逻辑。

这个分层清晰：语义层服务规划，执行层服务运行。后续新增工具时应该继续保持这两个文件同步。

## 13. 当前最值得继续坚持的原则

后续继续接大流程时，建议坚持这些规则：

- router 只输出短 JSON，不写冗长步骤说明。
- 工具只通过统一返回结构交换信息。
- 图片路径只走 `image` 和 `artifacts[].path`。
- 结构化信息放 `data`，给机器读。
- 文字摘要放 `text`，给 `$text_context` 和情报生成读。
- 展示工具必须显式 `display_only: true`。
- 重模型只通过模型池加载，不在工具内部重复加载。
- 不用自然语言描述上一步结果，统一用 `$...` 引用。
