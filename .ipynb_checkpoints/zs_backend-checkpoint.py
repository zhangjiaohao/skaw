#!/usr/bin/env python3
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Generator, Iterable, List, Optional

from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent
SKILLS_DIR = PROJECT_ROOT / "miskwa" / "skills"
DEFAULT_IMAGE = Path("/root/autodl-tmp/code/agent/test_imgs/0010.jpg")
DEFAULT_QUESTION = "侦察西南角港口附近船只动向"
OUTPUT_DIR = PROJECT_ROOT / "runtime_outputs" / "scenario_1"
MODEL_BASE_URL = os.environ.get("MISKWA_ROUTER_BASE_URL", "http://127.0.0.1:8000/v1")
MODEL_NAME = os.environ.get("MISKWA_ROUTER_MODEL", "qwen3.5-27b")
MODEL_API_KEY = os.environ.get("MISKWA_ROUTER_API_KEY", "sk-no-key-required")

PUBLIC_PLAN = "数据分析-轻量场景理解-目标检测-图像切割-目标检测-船只运动状态识别-关联分析-情报生成"
FORBIDDEN_PUBLIC_TERMS = ["qwen", "Qwen", "sam", "SAM", "yolo", "YOLO", "rf_detr", "molmo"]


@dataclass
class BackendEvent:
    event: str
    title: str
    content: str
    data: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        payload = {"event": self.event, "title": self.title, "content": self.content}
        if self.data is not None:
            payload["data"] = self.data
        return payload


def _assert_project_write_path(path: Path) -> Path:
    resolved = path.resolve()
    if PROJECT_ROOT not in [resolved, *resolved.parents]:
        raise ValueError(f"Refuse to write outside project root: {resolved}")
    return resolved


def _sanitize_public_text(text: str) -> str:
    replacements = {
        "qwen_vqa": "场景理解工具",
        "Qwen": "场景理解工具",
        "qwen": "场景理解工具",
        "sam3_segmenter": "目标分割工具",
        "SAM": "目标分割工具",
        "sam": "目标分割工具",
        "YOLO": "目标检测工具",
        "yolo": "目标检测工具",
        "rf_detr": "目标检测工具",
        "molmo2_locator": "开放定位工具",
        "molmo": "开放定位工具",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text


def _load_data_analyzer():
    module_path = SKILLS_DIR / "data_analyzer" / "image_metadata.py"
    spec = importlib.util.spec_from_file_location("miskwa_data_analyzer", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load data analyzer: {module_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_skill_knowledge() -> str:
    chunks: List[str] = []
    for skill_file in sorted(SKILLS_DIR.glob("*/SKILL.md")):
        text = skill_file.read_text(encoding="utf-8")
        chunks.append(f"## {skill_file.parent.name}\n{text}")
    return "\n\n".join(chunks)


def _event(event: str, title: str, content: str, data: Optional[Dict[str, Any]] = None) -> BackendEvent:
    return BackendEvent(event=event, title=title, content=_sanitize_public_text(content), data=data)


def analyze_image_data(image_path: Path) -> Dict[str, Any]:
    analyzer = _load_data_analyzer()
    return analyzer.analyze_image(str(image_path))


def crop_southwest_clip(image_path: Path, metadata: Dict[str, Any], size: int = 1024) -> Dict[str, Any]:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_path = _assert_project_write_path(OUTPUT_DIR / "clip_southwest_1024.jpg")

    width = int(metadata["width"])
    height = int(metadata["height"])
    crop_width = min(size, width)
    crop_height = min(size, height)

    # 图像像素坐标以左上角为原点；任务坐标以左下角为原点，因此西南角裁剪框位于像素 y 的底部区域。
    left = 0
    upper = height - crop_height
    right = left + crop_width
    lower = height

    with Image.open(image_path) as image:
        clip = image.crop((left, upper, right, lower))
        clip.save(output_path, quality=95)

    return {
        "clip_path": str(output_path),
        "clip_size": [crop_width, crop_height],
        "pixel_box_top_left_origin": [left, upper, right, lower],
        "task_coordinate_policy": metadata["coordinate_policy"],
        "task_origin": "图像左下角" if not metadata.get("has_geo") else "图像经纬度",
    }


def _fallback_router_lines(question: str, metadata: Dict[str, Any]) -> List[str]:
    resolution = f"{metadata['width']}x{metadata['height']}"
    geo = "存在经纬度" if metadata.get("has_geo") else "没有经纬度"
    return [
        f"任务目标已识别：围绕“{question}”开展西南角港口邻近海域侦察。",
        f"数据分析工具显示原图分辨率为 {resolution}，{geo}。",
        "由于原图属于大分辨率图像，整图不直接进入场景理解工具。",
        "先用轻量场景理解工具获取海洋与岛屿结构，再用目标检测工具寻找港口。",
        "没有经纬度时，以图像左下角作为坐标原点，选择西南角港口并切出 1024x1024 局部图。",
        "后续只在局部图上执行船只检测与船只运动状态识别。",
        "最后通过关联分析排除落在陆地或岛屿区域的错误船只结果，并生成文字情报。",
    ]


def _stream_router_from_model(question: str, metadata: Dict[str, Any], timeout_seconds: float = 8.0) -> Iterable[str]:
    try:
        from openai import OpenAI
    except Exception as exc:
        raise RuntimeError(f"OpenAI client unavailable: {exc}") from exc

    skill_knowledge = _load_skill_knowledge()
    prompt = f"""
你是遥感智能体后端的任务路由器。请根据 skills 知识，对外展示任务理解过程。

硬性要求：
1. 只输出可展示的任务理解、工具选择依据和下一步计划，不输出隐藏推理链。
2. 对外只能使用中文能力名：数据分析工具、场景理解工具、轻量场景理解工具、目标检测工具、图像切割、船只运动状态检测工具、关联分析、情报生成。
3. 禁止出现任何底层模型名、目录名或工程代号。
4. 本场景最终规划必须是：{PUBLIC_PLAN}
5. 原图分辨率过大时，说明不能直接对整图使用场景理解工具。

用户问题：{question}
数据分析结果：{json.dumps(metadata, ensure_ascii=False)}

skills 知识：
{skill_knowledge}
""".strip()

    client = OpenAI(base_url=MODEL_BASE_URL, api_key=MODEL_API_KEY, timeout=timeout_seconds)
    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=[
            {"role": "system", "content": "你负责生成中文、可展示、简洁的任务理解过程。"},
            {"role": "user", "content": prompt},
        ],
        temperature=0.1,
        max_tokens=900,
        stream=True,
    )

    buffer = ""
    for chunk in response:
        delta = chunk.choices[0].delta.content or ""
        if not delta:
            continue
        buffer += delta
        if any(sep in buffer for sep in ["\n", "。", "；"]):
            yield buffer
            buffer = ""
    if buffer:
        yield buffer


def _model_text(prompt: str, max_tokens: int = 700, timeout_seconds: float = 8.0) -> Optional[str]:
    try:
        from openai import OpenAI
        client = OpenAI(base_url=MODEL_BASE_URL, api_key=MODEL_API_KEY, timeout=timeout_seconds)
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": "你只输出中文汇报文本。对外不得出现底层模型名、目录名或工程代号。"},
                {"role": "user", "content": prompt},
            ],
            temperature=0.1,
            max_tokens=max_tokens,
        )
        return _sanitize_public_text(response.choices[0].message.content or "")
    except Exception:
        return None


def generate_final_intelligence(question: str, metadata: Dict[str, Any], clip: Dict[str, Any]) -> str:
    prompt = f"""
请生成一段适合汇报展示的中文情报结果。场景：{question}
已知：原图分辨率 {metadata['width']}x{metadata['height']}，{'有经纬度' if metadata.get('has_geo') else '无经纬度'}；后端已按西南角港口任务从图像左下角切出 1024x1024 局部图：{clip['clip_path']}。
当前版本中，数据分析工具和图像切割已实际执行；其他能力通过 skills 完成流程规划与可展示推理，后续实装后将替换为真实检测/分割结果。
必须提到：船只检测和船只运动状态识别均对局部图执行；关联分析会排除位于陆地/岛屿上的错误船只结果；错误案例进入案例库。
只使用中文能力名。
""".strip()
    text = _model_text(prompt)
    if text:
        return text
    return (
        "情报生成结果：系统已将任务聚焦到西南角港口邻近海域。数据分析确认原图为大分辨率图像且无经纬度，"
        "因此采用图像左下角为坐标原点，并切出 1024x1024 局部图作为后续侦察区域。"
        "后续船只检测与船只运动状态识别均限定在该局部图内执行；关联分析将结合海洋、岛屿和港口位置，"
        "排除落在陆地或岛屿区域的错误船只结果，并把错误案例纳入案例库，为后续微调准备数据。"
    )


def run_scenario_one(question: str = DEFAULT_QUESTION, image_path: Path = DEFAULT_IMAGE, use_model: bool = True) -> Generator[BackendEvent, None, None]:
    image_path = Path(image_path)

    yield _event("task_received", "接收任务", f"输入问题：{question}", {"image_path": str(image_path)})

    metadata = analyze_image_data(image_path)
    yield _event(
        "data_analysis",
        "数据分析工具",
        (
            f"已读取图像：分辨率 {metadata['width']}x{metadata['height']}，约 {metadata['megapixels']} 百万像素；"
            f"{'包含经纬度' if metadata['has_geo'] else '未发现经纬度'}；{metadata['coordinate_policy']}。"
        ),
        metadata,
    )

    yield _event("router_start", "任务理解过程", "开始根据 skills 输出任务理解过程。")
    streamed = False
    if use_model:
        try:
            for text in _stream_router_from_model(question, metadata):
                streamed = True
                yield _event("router_stream", "任务理解过程", text)
        except Exception as exc:
            yield _event("router_fallback", "任务理解过程", f"场景理解工具服务暂不可用，切换为本地 skills 规则：{exc}")

    if not streamed:
        for line in _fallback_router_lines(question, metadata):
            time.sleep(0.02)
            yield _event("router_stream", "任务理解过程", line)

    yield _event("planning", "开始任务规划", PUBLIC_PLAN, {"plan": PUBLIC_PLAN.split("-")})

    if metadata.get("is_large_image"):
        yield _event(
            "light_scene_understanding",
            "轻量场景理解工具",
            "原图分辨率过大，先对 sea、island 两类目标进行分割，用于建立海陆结构和港口候选区域。",
            {"text_prompts": ["sea", "island"], "implemented": False},
        )
    else:
        yield _event("scene_understanding", "场景理解工具", "图像分辨率允许直接进行整体场景理解。", {"implemented": True})

    yield _event(
        "harbor_detection",
        "目标检测工具",
        "在原图阶段检测港口候选目标，并根据西南角任务约束选择图像左下角附近港口。",
        {"target_class": "港口", "implemented": False},
    )

    clip = crop_southwest_clip(image_path, metadata)
    yield _event(
        "image_crop",
        "图像切割",
        f"已从图像左下角切出 {clip['clip_size'][0]}x{clip['clip_size'][1]} 局部图，后续船只检测与船只运动状态识别均在局部图执行。",
        clip,
    )

    yield _event(
        "ship_detection",
        "目标检测工具",
        "对局部图执行船只检测，输出船只数量与位置，供后续动向识别和关联分析使用。",
        {"target_class": "船", "image_path": clip["clip_path"], "implemented": False},
    )

    yield _event(
        "wake_detection",
        "船只运动状态检测工具",
        "对局部图执行船只尾迹分割，根据尾迹方向判断船只运动状态。",
        {"text_prompt": "船只尾迹", "image_path": clip["clip_path"], "implemented": False},
    )

    yield _event(
        "correlation_analysis",
        "关联分析",
        "统合海陆结构、港口位置、船只检测框和尾迹分割结果；若船只位于陆地或岛屿区域，则排除为错误结果并写入错误案例库。",
        {"validation_rules": ["船只不得位于陆地或岛屿区域", "尾迹应位于船只邻近海域", "目标需位于西南角港口关注区"], "implemented": False},
    )

    final_text = generate_final_intelligence(question, metadata, clip) if use_model else generate_final_intelligence(question, metadata, clip)
    yield _event("intelligence", "情报生成", final_text, {"clip_path": clip["clip_path"], "plan": PUBLIC_PLAN})


def iter_json_lines(events: Iterable[BackendEvent]) -> Iterable[str]:
    for event in events:
        yield json.dumps(event.to_dict(), ensure_ascii=False) + "\n"


def create_app():
    from fastapi import FastAPI, Query
    from fastapi.responses import StreamingResponse

    app = FastAPI(title="遥感智能体汇报后端", version="0.1.0")

    @app.get("/health")
    def health() -> Dict[str, str]:
        return {"status": "ok"}

    @app.get("/scenario/1/stream")
    def scenario_one_stream(
        question: str = Query(DEFAULT_QUESTION),
        image_path: str = Query(str(DEFAULT_IMAGE)),
        use_model: bool = Query(True),
    ):
        events = run_scenario_one(question=question, image_path=Path(image_path), use_model=use_model)
        return StreamingResponse(iter_json_lines(events), media_type="application/x-ndjson")

    @app.get("/scenario/1/run")
    def scenario_one_run(
        question: str = Query(DEFAULT_QUESTION),
        image_path: str = Query(str(DEFAULT_IMAGE)),
        use_model: bool = Query(True),
    ) -> List[Dict[str, Any]]:
        return [event.to_dict() for event in run_scenario_one(question=question, image_path=Path(image_path), use_model=use_model)]

    return app


def main() -> int:
    parser = argparse.ArgumentParser(description="场景一汇报后端")
    parser.add_argument("--question", default=DEFAULT_QUESTION)
    parser.add_argument("--image", default=str(DEFAULT_IMAGE))
    parser.add_argument("--no-model", action="store_true", help="不连接场景理解工具服务，仅使用本地 skills 规则")
    parser.add_argument("--json", action="store_true", help="以 NDJSON 输出事件")
    args = parser.parse_args()

    events = run_scenario_one(question=args.question, image_path=Path(args.image), use_model=not args.no_model)
    if args.json:
        for line in iter_json_lines(events):
            sys.stdout.write(line)
            sys.stdout.flush()
    else:
        for event in events:
            payload = event.to_dict()
            print(f"\n【{payload['title']}】")
            print(payload["content"])
            if payload.get("data") is not None:
                print(json.dumps(payload["data"], ensure_ascii=False, indent=2))
    return 0


try:
    app = create_app()
except ModuleNotFoundError:
    app = None


if __name__ == "__main__":
    raise SystemExit(main())
