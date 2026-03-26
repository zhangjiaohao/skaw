#!/usr/bin/env python3
"""
Qwen VQA Image Understanding Script

This script provides the implementation for the image_understanding tool.
"""

import sys
import os
import argparse
import logging
from typing import Dict, Any, Optional

# 添加项目根目录到Python路径
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from miskwa.skills.qwen_vqa import QwenVQA


def setup_logging():
    """设置日志配置"""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )


def parse_arguments():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        description='Qwen VQA Image Understanding Tool'
    )

    parser.add_argument(
        '--prompt',
        type=str,
        required=True,
        help='用户提出的自然语言问题或描述请求'
    )

    parser.add_argument(
        '--context',
        type=str,
        default=None,
        help='可选的上下文信息，帮助理解场景'
    )

    parser.add_argument(
        '--output',
        type=str,
        default=None,
        help='输出文件路径'
    )

    parser.add_argument(
        '--model',
        type=str,
        default='Qwen-VL',
        help='使用的模型名称'
    )

    parser.add_argument(
        '--device',
        type=str,
        default='auto',
        help='运行设备 (cuda/cpu/auto)'
    )

    parser.add_argument(
        '--max-length',
        type=int,
        default=512,
        help='生成的最大长度'
    )

    parser.add_argument(
        '--temperature',
        type=float,
        default=0.7,
        help='采样温度'
    )

    parser.add_argument(
        '--top-p',
        type=float,
        default=0.9,
        help='Top-p采样参数'
    )

    return parser.parse_args()


def main():
    """主函数"""
    setup_logging()
    logger = logging.getLogger(__name__)

    try:
        # 解析参数
        args = parse_arguments()

        # 初始化VQA工具
        vqa = QwenVQA(
            model_name=args.model,
            device=args.device,
            max_length=args.max_length,
            temperature=args.temperature,
            top_p=args.top_p
        )

        logger.info(f"使用模型: {args.model}")
        logger.info(f"设备: {args.device}")
        logger.info(f"提示词: {args.prompt}")

        # 执行图像理解
        result = vqa.image_understanding(
            prompt=args.prompt,
            context=args.context
        )

        logger.info("图像理解完成")
        logger.info(f"结果长度: {len(result)}字符")

        # 输出结果
        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                f.write(result)
            logger.info(f"结果已保存到: {args.output}")
        else:
            print(result)

        return 0

    except Exception as e:
        logger.error(f"处理失败: {e}")
        return 1


if __name__ == '__main__':
    sys.exit(main())