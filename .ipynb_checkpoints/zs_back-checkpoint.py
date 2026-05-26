#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import time
from typing import Any, Dict, Iterable, List

import requests


API_URL = "http://127.0.0.1:8000/v1/chat/completions"
QUESTION = "侦察西南角港口附近船只动向"
TOOLS = [
    "数据分析",
    "轻量场景理解",
    "图像切割",
    "目标检测",
    "船只运动状态识别",
    "关联分析",
    "情报生成",
]


def build_prompt(output_mode: str) -> str:
    json_requirement = ""
    if output_mode == "plan":
        json_requirement = """

额外要求：
你最后必须输出严格 JSON，不要 Markdown，不要额外文字。格式为：
{
  "tool_sequence": ["工具1", "工具2"],
  "brief_reason": "一句话说明为什么这样安排"
}
""".rstrip()

    return f"""
你是一个遥感侦察智能体的主控模型。

用户任务：{QUESTION}

你手里可以调用这些工具：
{chr(10).join(f"- {tool}" for tool in TOOLS)}

要求：
1. 你的所有思考和回答都必须使用中文。
2. 现在不要实际执行工具，只分析应该按什么顺序调用工具。
3. 对每一步说明：调用哪个工具、为什么调用、它的输入是什么、期望输出是什么。
4. 最后给出一条清晰的工具调用链。
5. 不要使用工具列表之外的工具。{json_requirement}
""".strip()


def iter_model_events(prompt: str) -> Iterable[Dict[str, str]]:
    payload = {
        "model": "qwen",
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 4096,
        "temperature": 0.2,
        "stream": True,
    }

    headers = {"Content-Type": "application/json"}
    with requests.post(API_URL, headers=headers, json=payload, stream=True, timeout=300) as response:
        if response.status_code != 200:
            raise RuntimeError(f"请求失败，状态码: {response.status_code}\n错误详情: {response.text}")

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
                yield {"kind": "raw", "text": line}
                continue

            choices = chunk.get("choices") or []
            if not choices:
                continue

            delta = choices[0].get("delta") or {}
            for key in ("reasoning_content", "thinking", "reasoning"):
                value = delta.get(key)
                if value:
                    yield {"kind": "thinking", "text": str(value)}

            content = delta.get("content")
            if content:
                yield {"kind": "content", "text": str(content)}

            text = choices[0].get("text")
            if text:
                yield {"kind": "content", "text": str(text)}


def extract_json_object(text: str) -> Dict[str, Any]:
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("模型正文中没有找到 JSON 对象")
    return json.loads(text[start : end + 1])


def main() -> int:
    parser = argparse.ArgumentParser(description="最小化遥感智能体规划测试脚本")
    parser.add_argument(
        "--output-mode",
        choices=["all", "content", "plan"],
        default="all",
        help="all=输出thinking和正文；content=只输出正文；plan=只输出工具调用顺序",
    )
    args = parser.parse_args()

    start_time = time.perf_counter()
    prompt = build_prompt(args.output_mode)
    content_chunks: List[str] = []

    print(f"正在将任务发送至 {API_URL}：{QUESTION}\n")

    try:
        for event in iter_model_events(prompt):
            kind = event["kind"]
            text = event["text"]

            if kind == "content":
                content_chunks.append(text)

            if args.output_mode == "all":
                print(text, end="", flush=True)
            elif args.output_mode == "content" and kind == "content":
                print(text, end="", flush=True)

        content_text = "".join(content_chunks)
        if args.output_mode == "plan":
            result = extract_json_object(content_text)
            sequence = result.get("tool_sequence", [])
            if not isinstance(sequence, list):
                raise ValueError("tool_sequence 不是列表")
            print("工具调用顺序：" + "-".join(str(item) for item in sequence))

        elapsed = time.perf_counter() - start_time
        print(f"\n总耗时：{elapsed:.3f} 秒")
        return 0

    except requests.exceptions.ConnectionError:
        elapsed = time.perf_counter() - start_time
        print("连接失败，请检查 llama-server 是否已经在 8000 端口成功启动。")
        print(f"总耗时：{elapsed:.3f} 秒")
        return 1
    except requests.exceptions.Timeout:
        elapsed = time.perf_counter() - start_time
        print("请求超时。")
        print(f"总耗时：{elapsed:.3f} 秒")
        return 1
    except Exception as exc:
        elapsed = time.perf_counter() - start_time
        print(f"运行失败：{exc}")
        print(f"总耗时：{elapsed:.3f} 秒")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
