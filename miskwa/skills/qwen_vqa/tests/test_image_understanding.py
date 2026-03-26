#!/usr/bin/env python3
"""
Qwen VQA Image Understanding Tests
"""

import unittest
import os
import sys
from unittest.mock import patch, MagicMock

# 添加项目根目录到Python路径
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from miskwa.skills.qwen_vqa import QwenVQA


class TestQwenVQA(unittest.TestCase):
    """Qwen VQA 功能测试"""

    def setUp(self):
        """测试前准备"""
        self.vqa = QwenVQA()

    def test_basic_understanding(self):
        """测试基本图像理解功能"""
        result = self.vqa.image_understanding(
            prompt="测试问题",
            context="测试上下文"
        )
        self.assertIsInstance(result, str)
        self.assertTrue(len(result) > 0)
        self.assertIn("测试", result)

    def test_batch_processing(self):
        """测试批处理功能"""
        results = self.vqa.batch_understanding([
            {"prompt": "问题1", "context": "上下文1"},
            {"prompt": "问题2", "context": "上下文2"}
        ])
        self.assertEqual(len(results), 2)
        self.assertIsInstance(results[0], str)
        self.assertIsInstance(results[1], str)

    def test_error_handling(self):
        """测试错误处理"""
        # 测试空提示词
        with self.assertRaises(ValueError):
            self.vqa.image_understanding(prompt="")

        # 测试None上下文
        result = self.vqa.image_understanding(
            prompt="测试问题",
            context=None
        )
        self.assertIsInstance(result, str)

    @patch('miskwa.skills.qwen_vqa.QwenVQA._load_model')
    def test_model_loading(self, mock_load_model):
        """测试模型加载"""
        mock_model = MagicMock()
        mock_load_model.return_value = mock_model

        vqa = QwenVQA()
        self.assertEqual(vqa.model, mock_model)
        mock_load_model.assert_called_once()

    def test_configuration(self):
        """测试配置选项"""
        # 测试不同配置
        vqa_custom = QwenVQA(
            model_name="custom_model",
            max_length=256,
            temperature=0.5
        )

        self.assertEqual(vqa_custom.model_name, "custom_model")
        self.assertEqual(vqa_custom.max_length, 256)
        self.assertEqual(vqa_custom.temperature, 0.5)


class TestCommandLineInterface(unittest.TestCase):
    """命令行接口测试"""

    @patch('argparse.ArgumentParser.parse_args')
    @patch('miskwa.skills.qwen_vqa.main')
    def test_cli_arguments(self, mock_main, mock_parse_args):
        """测试命令行参数解析"""
        # 模拟参数
        mock_args = MagicMock()
        mock_args.prompt = "测试问题"
        mock_args.context = "测试上下文"
        mock_args.output = None
        mock_args.model = "Qwen-VL"
        mock_args.device = "cuda"
        mock_args.max_length = 512
        mock_args.temperature = 0.7
        mock_args.top_p = 0.9

        mock_parse_args.return_value = mock_args

        # 运行CLI
        sys.argv = ['image_understanding.py', '--prompt', '测试问题']
        # 这里只是测试参数解析，不实际运行main
        mock_parse_args.assert_called_once()


if __name__ == '__main__':
    unittest.main()