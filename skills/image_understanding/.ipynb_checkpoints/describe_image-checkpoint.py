#!/usr/bin/env python3
from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path
from typing import Any, Dict

import requests


DEFAULT_API_URL = "http://127.0.0.1:8000/v1/chat/completions"


def encode_image(image_path: Path) -> str:
    with open(image_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode("utf-8")


def image_mime(image_path: Path) -> str:
    suffix = image_path.suffix.lower()
    if suffix in {".jpg", ".jpeg"}:
        return "jpeg"
    if suffix == ".png":
        return "png"
    return "jpeg"


def call_model(api_url: str, image_path: Path, prompt: str, max_tokens: int, temperature: float) -> str:
    base64_image = encode_image(image_path)
    payload: Dict[str, Any] = {
        "model": "qwen",
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/{image_mime(image_path)};base64,{base64_image}"},
                    },
                ],
            }
        ],
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": False,
    }
    response = requests.post(api_url, headers={"Content-Type": "application/json"}, json=payload, timeout=300)
    response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"] or ""


def main() -> int:
    parser = argparse.ArgumentParser(description="图像理解工具执行层：调用图文模型描述/理解图像")
    parser.add_argument("--image", required=True, help="本地图像路径")
    parser.add_argument("--prompt", required=True, help="图像理解问题")
    parser.add_argument("--api-url", default=DEFAULT_API_URL)
    parser.add_argument("--max-tokens", type=int, default=2048)
    parser.add_argument("--temperature", type=float, default=0.2)
    args = parser.parse_args()

    image_path = Path(args.image)
    if not image_path.exists():
        print(json.dumps({"ok": False, "error": f"image not found: {image_path}"}, ensure_ascii=False))
        return 1

    try:
        text = call_model(args.api_url, image_path, args.prompt, args.max_tokens, args.temperature)
        print(json.dumps({"ok": True, "text": text}, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
