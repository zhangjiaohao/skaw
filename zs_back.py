#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import time
from typing import Any, Dict, Iterable, List

import requests

from core import SkillRegistry
from core.settings import DEFAULT_QUESTION, ROUTER_API_URL, ROUTER_MODEL, SCENE_SKILL_PATH, SKILLS_DIR


API_URL = ROUTER_API_URL
QUESTION = DEFAULT_QUESTION


def scene_context_for(question: str) -> str:
    path = __import__("pathlib").Path(SCENE_SKILL_PATH)
    if question.strip() == QUESTION and path.exists():
        return path.read_text(encoding="utf-8").strip()
    return ""


def build_prompt(registry: SkillRegistry) -> str:
    scene_context = scene_context_for(QUESTION)
    if scene_context:
        sections = [scene_context, f"用户任务：{QUESTION}"]
    else:
        sections = [registry.system_prompt(), f"用户任务：{QUESTION}"]
    return "\n\n".join(section for section in sections if section).strip()


def iter_model_events(prompt: str) -> Iterable[Dict[str, str]]:
    payload = {
        "model": ROUTER_MODEL,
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
    registry = SkillRegistry(SKILLS_DIR)
    prompt = build_prompt(registry)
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
