from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Dict, Iterable

import requests


class RouterClient:
    """Minimal llama-server client matching the verified OpenAI-compatible API."""

    def __init__(self, api_url: str = "http://127.0.0.1:8000/v1/chat/completions", model: str = "qwen") -> None:
        self.api_url = api_url
        self.model = model

    def _post(self, payload: dict) -> requests.Response:
        session = requests.Session()
        session.trust_env = False
        return session.post(self.api_url, headers={"Content-Type": "application/json"}, json=payload, timeout=300)

    def chat_text(self, prompt: str, *, max_tokens: int = 4096, temperature: float = 0.2) -> str:
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False,
        }
        response = self._post(payload)
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"] or ""

    def chat_vision(self, image_path: str | Path, prompt: str, *, max_tokens: int = 2048, temperature: float = 0.2) -> str:
        path = Path(image_path)
        encoded = base64.b64encode(path.read_bytes()).decode("utf-8")
        suffix = path.suffix.lower().lstrip(".") or "jpeg"
        mime = "jpeg" if suffix in {"jpg", "jpeg"} else suffix
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": f"data:image/{mime};base64,{encoded}"}},
                    ],
                }
            ],
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False,
        }
        response = self._post(payload)
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"] or ""

    def stream_text(self, prompt: str, *, max_tokens: int = 4096, temperature: float = 0.2) -> Iterable[Dict[str, str]]:
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": True,
        }
        session = requests.Session()
        session.trust_env = False
        with session.post(self.api_url, headers={"Content-Type": "application/json"}, json=payload, stream=True, timeout=300) as response:
            response.raise_for_status()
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
                    if delta.get(key):
                        yield {"kind": "thinking", "text": str(delta[key])}
                if delta.get("content"):
                    yield {"kind": "content", "text": str(delta["content"])}
