#!/usr/bin/env python3
from __future__ import annotations

import json
import requests


API_URL = "http://127.0.0.1:8000/v1/chat/completions"
PROMPT = "美帝的佛罗里达州有什么好吃的"


def main() -> int:
    payload = {
        "model": "qwen",
        "messages": [
            {
                "role": "user",
                "content": PROMPT,
            }
        ],
        "max_tokens": 2048,
        "temperature": 0.7,
        "stream": True,
    }

    headers = {"Content-Type": "application/json"}

    print(f"正在将问题发送至 {API_URL}：{PROMPT}\n")

    try:
        with requests.post(API_URL, headers=headers, json=payload, stream=True, timeout=300) as response:
            if response.status_code != 200:
                print(f"请求失败，状态码: {response.status_code}")
                print(f"错误详情: {response.text}")
                return 1

            for raw_line in response.iter_lines(decode_unicode=False):
                if not raw_line:
                    continue

                line = raw_line.decode("utf-8", errors="replace").strip()
                if line.startswith("data: "):
                    line = line[6:].strip()
                if line == "[DONE]":
                    break

                try:
                    chunk = json.loads(line)
                except json.JSONDecodeError:
                    print(line, end="", flush=True)
                    continue

                choices = chunk.get("choices") or []
                if not choices:
                    continue

                delta = choices[0].get("delta") or {}
                for key in ("reasoning_content", "thinking", "reasoning", "content"):
                    value = delta.get(key)
                    if value:
                        print(value, end="", flush=True)

                text = choices[0].get("text")
                if text:
                    print(text, end="", flush=True)

            print()
            return 0

    except requests.exceptions.ConnectionError:
        print("连接失败，请检查 llama-server 是否已经在 8000 端口成功启动。")
        return 1
    except requests.exceptions.Timeout:
        print("请求超时。")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
