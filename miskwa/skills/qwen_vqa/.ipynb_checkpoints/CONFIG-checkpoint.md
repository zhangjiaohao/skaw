# Qwen VQA 配置说明

## 模型配置

### 基础配置

```python
config = {
    "model_name": "Qwen-VL",
    "device": "cuda" if torch.cuda.is_available() else "cpu",
    "max_length": 512,
    "temperature": 0.7,
    "top_p": 0.9
}
```

### 高级配置选项

| 参数 | 类型 | 默认值 | 描述 |
|------|------|--------|------|
| `model_name` | str | "Qwen-VL" | 使用的模型名称 |
| `device` | str | "cuda"或"cpu" | 运行设备 |
| `max_length` | int | 512 | 生成的最大长度 |
| `temperature` | float | 0.7 | 采样温度 |
| `top_p` | float | 0.9 | Top-p采样参数 |
| `num_beams` | int | 1 | Beam搜索数量 |
| `do_sample` | bool | True | 是否使用采样 |

## 参数说明

### image_understanding 工具参数

| 参数 | 类型 | 必需 | 描述 |
|------|------|------|------|
| `prompt` | str | 是 | 用户提出的自然语言问题或描述请求 |
| `context` | str | 否 | 可选的上下文信息，帮助理解场景 |

## 资源文件

### 提示词模板

位于 `resources/prompts/` 目录下的提示词模板：

- `default_prompt.txt`: 默认提示词模板
- `scene_description.txt`: 场景描述专用模板
- `question_answering.txt`: 问答专用模板

### 示例模板内容

```txt
# default_prompt.txt
请分析以下图像并回答问题：

图像内容：[图像描述]
用户问题：[用户问题]

请提供详细的分析和回答：
```

## 性能优化

### 批处理

```python
# 批处理示例
results = vqa.batch_understanding([
    {"prompt": "问题1", "context": "上下文1"},
    {"prompt": "问题2", "context": "上下文2"}
])
```

### 缓存机制

- 启用模型缓存以减少重复加载时间
- 使用GPU加速推理过程
- 考虑使用量化模型以减少内存占用

## 错误处理

### 常见错误

- `ModelLoadError`: 模型加载失败
- `ImageProcessingError`: 图像处理错误
- `TimeoutError`: 推理超时

### 错误处理建议

```python
try:
    result = vqa.image_understanding(prompt="描述场景")
except Exception as e:
    logger.error(f"VQA处理失败: {e}")
    # 回退到备用方案或返回错误信息
```

## 监控和日志

### 日志级别

- `DEBUG`: 详细调试信息
- `INFO`: 一般信息
- `WARNING`: 警告信息
- `ERROR`: 错误信息

### 性能指标

- 推理时间
- 内存使用情况
- 处理的图像数量

## 版本信息

- 当前版本: 1.0.0
- 最后更新: 2026-03-26
- 兼容性: 与Router 0.0.0.1+ 兼容

## 联系支持

如有配置问题，请联系 MiSKWA 团队。