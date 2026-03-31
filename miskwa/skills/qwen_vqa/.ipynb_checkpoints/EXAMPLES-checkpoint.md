# Qwen VQA 使用示例

## 基本示例

### 场景描述

```python
from miskwa.skills.qwen_vqa import QwenVQA

# 初始化VQA工具
vqa = QwenVQA()

# 场景描述示例
result = vqa.image_understanding(
    prompt="描述这张图的场景",
    context="这是一张高分辨率的遥感图像"
)

print(result)
# 输出: "这是一张显示城市景观的遥感图像，包含建筑物、道路和绿地..."
```

### 开放问答

```python
# 问答示例
result = vqa.image_understanding(
    prompt="这张图中有什么主要的地物类型？",
    context="图像显示了一个工业区域"
)

print(result)
# 输出: "主要的地物类型包括工厂建筑、储罐和运输道路..."
```

## 高级示例

### 复杂推理

```python
# 复杂推理示例
result = vqa.image_understanding(
    prompt="分析这张图中不同地物的分布特征和相互关系",
    context="图像显示了一个混合用途区域，包含住宅、商业和工业设施"
)

print(result)
# 输出: "分析显示住宅区主要分布在北部，商业区集中在中心，工业设施位于南部..."
```

### 批处理示例

```python
# 批处理多个问题
results = vqa.batch_understanding([
    {"prompt": "描述场景", "context": "城市区域"},
    {"prompt": "主要地物类型", "context": "工业区域"},
    {"prompt": "分析变化趋势", "context": "年度对比图像"}
])

for result in results:
    print(result)
```

## 与其他工具的联动示例

### 与rf_detr结合（检测+理解）

```python
from miskwa.skills.rf_detr import RFDetr
from miskwa.skills.qwen_vqa import QwenVQA

# 先检测目标
detr = RFDetr()
detections = detr.detect_objects(image_path="image.jpg")

# 基于检测结果进行理解
vqa = QwenVQA()
result = vqa.image_understanding(
    prompt="描述检测到的目标及其场景",
    context=f"检测到{len(detections)}个目标：{detections}"
)

print(result)
```

### 与sam3_segmenter结合（分割+理解）

```python
from miskwa.skills.sam3_segmenter import SAM3Segmenter
from miskwa.skills.qwen_vqa import QwenVQA

# 先分割区域
segmenter = SAM3Segmenter()
segments = segmenter.segment_image(image_path="image.jpg", prompt="建筑物")

# 基于分割结果进行理解
vqa = QwenVQA()
result = vqa.image_understanding(
    prompt="分析分割出的建筑物特征",
    context=f"分割出{len(segments)}个建筑物区域"
)

print(result)
```

## 错误处理示例

### 超时处理

```python
try:
    result = vqa.image_understanding(
        prompt="详细描述这个复杂场景",
        timeout=30  # 30秒超时
    )
except TimeoutError:
    print("处理超时，请尝试简化问题")
except Exception as e:
    print(f"处理失败: {e}")
```

### 资源不足处理

```python
try:
    result = vqa.image_understanding(
        prompt="分析高分辨率图像",
        max_memory="2GB"  # 限制内存使用
    )
except MemoryError:
    print("内存不足，请降低图像分辨率或简化问题")
```

## 性能优化示例

### 使用缓存

```python
# 启用模型缓存
vqa = QwenVQA(use_cache=True)

# 多次调用将使用缓存，提高性能
result1 = vqa.image_understanding(prompt="问题1")
result2 = vqa.image_understanding(prompt="问题2")
```

### 并行处理

```python
from concurrent.futures import ThreadPoolExecutor

# 并行处理多个图像
with ThreadPoolExecutor(max_workers=4) as executor:
    futures = []
    for image_path in image_paths:
        future = executor.submit(
            vqa.image_understanding,
            prompt="描述场景",
            image_path=image_path
        )
        futures.append(future)

    results = [future.result() for future in futures]
```

## 测试示例

### 单元测试

```python
import unittest
from miskwa.skills.qwen_vqa import QwenVQA

class TestQwenVQA(unittest.TestCase):
    def setUp(self):
        self.vqa = QwenVQA()

    def test_basic_understanding(self):
        result = self.vqa.image_understanding(
            prompt="测试问题",
            context="测试上下文"
        )
        self.assertIsInstance(result, str)
        self.assertTrue(len(result) > 0)

    def test_batch_processing(self):
        results = self.vqa.batch_understanding([
            {"prompt": "问题1", "context": "上下文1"},
            {"prompt": "问题2", "context": "上下文2"}
        ])
        self.assertEqual(len(results), 2)

if __name__ == '__main__':
    unittest.main()
```

### 集成测试

```python
def test_integration():
    # 测试整个流程
    detr = RFDetr()
    segmenter = SAM3Segmenter()
    vqa = QwenVQA()

    # 检测
    detections = detr.detect_objects("test_image.jpg")

    # 分割
    segments = segmenter.segment_image("test_image.jpg", prompt="建筑物")

    # 理解
    result = vqa.image_understanding(
        prompt="分析检测结果和分割结果",
        context=f"检测到{len(detections)}个目标，分割出{len(segments)}个区域"
    )

    assert "分析" in result
    assert "检测" in result
    assert "分割" in result
```

## 最佳实践

1. **问题简化**：将复杂问题分解为多个简单问题
2. **上下文提供**：提供足够的上下文信息提高理解准确性
3. **错误处理**：实现适当的错误处理和回退机制
4. **性能监控**：监控推理时间和资源使用
5. **结果验证**：对关键结果进行验证和校准

这些示例展示了Qwen VQA skill的各种使用场景和最佳实践。