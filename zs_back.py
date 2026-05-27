#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import time
from typing import Dict, Iterable

import requests

from core import SkillRegistry
from core.settings import DEFAULT_IMAGE_BY_QUESTION, DEFAULT_QUESTION, FIXED_SCENE_QUESTIONS, ROUTER_API_URL, ROUTER_MODEL, SCENE_SKILL_PATH, SKILLS_DIR


API_URL = ROUTER_API_URL


def scene_context_for(question: str) -> str:
    path = __import__("pathlib").Path(SCENE_SKILL_PATH)
    if question.strip() in FIXED_SCENE_QUESTIONS and path.exists():
        return path.read_text(encoding="utf-8").strip()
    return ""


def image_for_question(question: str, image_path: str | None) -> str:
    if image_path:
        return image_path
    return DEFAULT_IMAGE_BY_QUESTION.get(question.strip(), "")


def build_prompt(registry: SkillRegistry, question: str, image_path: str, error_injection: bool = False) -> str:
    scene_context = scene_context_for(question)
    runtime_sections = [f"用户任务：{question}"]
    if image_path:
        runtime_sections.append(f"输入图像：{image_path}")
    if error_injection:
        runtime_sections.append("运行时事件：错误注入已触发，突发程序调用，显存不足。请在思考中说明风险，并调整工具规划。")

    if scene_context:
        sections = [scene_context, *runtime_sections]
    else:
        sections = [registry.system_prompt(), *runtime_sections]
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



def main() -> int:
    parser = argparse.ArgumentParser(description="最小化遥感智能体规划测试脚本")
    parser.add_argument("--question", default=DEFAULT_QUESTION, help="用户问题")
    parser.add_argument("--image", default=None, help="输入图像路径；不填则按固定问题自动选择")
    parser.add_argument("--error-injection", action="store_true", help="注入显存不足风险，触发降级规划")
    args = parser.parse_args()

    start_time = time.perf_counter()
    registry = SkillRegistry(SKILLS_DIR)
    question = args.question
    image_path = image_for_question(question, args.image)
    prompt = build_prompt(registry, question, image_path, error_injection=args.error_injection)
    print(f"正在将任务发送至 {API_URL}：{question}\n")

    try:
        for event in iter_model_events(prompt):
            print(event["text"], end="", flush=True)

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
