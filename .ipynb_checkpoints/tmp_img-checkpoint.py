#!/usr/bin/env python3
from __future__ import annotations

import base64
import json
from pathlib import Path

import requests


API_URL = "http://127.0.0.1:8000/v1/chat/completions"
IMAGE_PATH = Path("/root/autodl-tmp/code/agent/test_imgs/compare/f/1201.png")
PROMPT = "描述这张图像"


def encode_image(image_path: Path) -> str:
    with open(image_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode("utf-8")


def main() -> int:
    if not IMAGE_PATH.exists():
        print(f"错误: 找不到文件 {IMAGE_PATH}")
        return 1

    base64_image = encode_image(IMAGE_PATH)
    payload = {
        "model": "qwen",
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": PROMPT},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{base64_image}"
                        },
                    },
                ],
            }
        ],
        "max_tokens": 2048,
        "temperature": 0.2,
        "stream": False,
    }

    headers = {"Content-Type": "application/json"}
    print(f"正在将 {IMAGE_PATH} 发送至 {API_URL} 进行推理，请稍候...\n")

    try:
        response = requests.post(API_URL, headers=headers, json=payload, timeout=300)
        if response.status_code == 200:
            result = response.json()
            reply = result["choices"][0]["message"]["content"]
            print("模型回复：")
            print("-" * 40)
            print(reply)
            print("-" * 40)
            return 0

        print(f"请求失败，状态码: {response.status_code}")
        print(f"错误详情: {response.text}")
        return 1

    except requests.exceptions.ConnectionError:
        print("连接失败，请检查 llama-server 是否已经在 8000 端口成功启动。")
        return 1
    except requests.exceptions.Timeout:
        print("请求超时。")
        return 1
    except json.JSONDecodeError as exc:
        print(f"响应不是合法 JSON: {exc}")
        print(response.text)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
