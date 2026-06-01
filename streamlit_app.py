
from __future__ import annotations

import html
import json
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List

import psutil
import streamlit as st

from core import DEFAULT_MODEL_POOL, SkillRegistry, ToolExecutor
from core.router_client import RouterClient
from core.settings import ROUTER_API_URL, ROUTER_MODEL, SKILLS_DIR
from long_zs_test import build_prompt, extract_json_payload, normalize_plan

APP_TITLE = "分析智能体"
IMAGE_ROOT = Path("/root/autodl-tmp/code/agent/test_imgs")
PRESET_PROMPTS = ["侦察西南角港口附近船只动向", "汇报该区域情况"]
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}


def list_images() -> List[Path]:
    if not IMAGE_ROOT.exists():
        return []
    return sorted(path for path in IMAGE_ROOT.rglob("*") if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES)


def rel_label(path: Path) -> str:
    try:
        return str(path.relative_to(IMAGE_ROOT))
    except ValueError:
        return str(path)


def apply_preset() -> None:
    preset = st.session_state.get("preset_prompt")
    if preset in PRESET_PROMPTS:
        st.session_state["prompt_text"] = preset


def css() -> None:
    st.markdown(
        """
        <style>
        .block-container { padding-top: 1.1rem; padding-bottom: 1.5rem; max-width: 1480px; }
        h1 { font-size: 1.7rem !important; margin-bottom: 0.7rem !important; }
        h2, h3 { letter-spacing: 0; }
        div[data-testid="stVerticalBlock"] { gap: 0.65rem; }
        .panel-title { font-weight: 650; font-size: 0.95rem; margin: 0.15rem 0 0.25rem; }
        .logbox {
            height: 430px;
            overflow-y: auto;
            border: 1px solid #d8dde6;
            border-radius: 6px;
            background: #0f1720;
            color: #d7e2ee;
            padding: 0.7rem;
            font-size: 0.86rem;
            line-height: 1.45;
        }
        .logbox pre { white-space: pre-wrap; word-break: break-word; margin: 0; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
        .resultbox {
            min-height: 230px;
            border: 1px solid #d8dde6;
            border-radius: 6px;
            background: #ffffff;
            padding: 0.75rem 0.85rem;
            font-size: 0.95rem;
            line-height: 1.65;
        }
        .metricbox {
            border: 1px solid #d8dde6;
            border-radius: 6px;
            padding: 0.6rem 0.75rem;
            background: #f8fafc;
            font-size: 0.88rem;
            line-height: 1.45;
            min-height: 74px;
        }
        .muted { color: #64748b; }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_log(container: Any, text: str) -> None:
    safe = html.escape(text or "")
    container.markdown(f"<div class='logbox'><pre>{safe}</pre></div>", unsafe_allow_html=True)


def render_result(container: Any, text: str) -> None:
    safe = html.escape(text or "结果将在这里显示。")
    container.markdown(f"<div class='resultbox'>{safe.replace(chr(10), '<br>')}</div>", unsafe_allow_html=True)


def router_candidate_pids() -> set[int]:
    candidates: set[int] = set()
    for proc in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            cmdline = " ".join(proc.info.get("cmdline") or [])
            name = proc.info.get("name") or ""
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        text = f"{name} {cmdline}".lower()
        if any(key in text for key in ("llama", "qwen", "router")) and "streamlit" not in text:
            candidates.add(int(proc.info["pid"]))
    return candidates


def run_nvidia_smi(args: List[str]) -> str:
    try:
        return subprocess.check_output(["nvidia-smi", *args], text=True, stderr=subprocess.DEVNULL, timeout=2).strip()
    except Exception:
        return ""


def gpu_summary() -> str:
    total = run_nvidia_smi([
        "--query-gpu=utilization.gpu,memory.used,memory.total",
        "--format=csv,noheader,nounits",
    ])
    apps = run_nvidia_smi([
        "--query-compute-apps=pid,used_memory",
        "--format=csv,noheader,nounits",
    ])
    if not total:
        return "GPU\n未检测到 nvidia-smi"

    util, used, cap = [part.strip() for part in total.splitlines()[0].split(",")[:3]]
    pids = router_candidate_pids()
    router_mem = 0
    router_lines: List[str] = []
    for line in apps.splitlines():
        parts = [part.strip() for part in line.split(",")]
        if len(parts) < 2:
            continue
        try:
            pid = int(parts[0])
            mem = int(parts[1])
        except ValueError:
            continue
        if pid in pids:
            router_mem += mem
            router_lines.append(f"PID {pid}: {mem} MiB")

    if router_lines:
        return f"Router GPU\n显存 {router_mem} MiB\n" + "\n".join(router_lines[:2])
    return f"GPU 总览\n利用率 {util}%\n显存 {used}/{cap} MiB"


def render_gpu(container: Any) -> None:
    safe = html.escape(gpu_summary())
    container.markdown(f"<div class='metricbox'><pre>{safe}</pre></div>", unsafe_allow_html=True)


def latest_image_artifact(result: Dict[str, Any]) -> Path | None:
    for artifact in result.get("artifacts") or []:
        if artifact.get("kind") == "image" and artifact.get("path"):
            path = Path(str(artifact["path"]))
            if path.exists():
                return path
    return None


def append_log(log: str, line: str) -> str:
    return f"{log}\n{line}" if log else line


def inject_final_prompt(plan: Dict[str, Any], prompt: str) -> Dict[str, Any]:
    for call in plan.get("c", []):
        if isinstance(call, list) and len(call) == 2 and call[0] == "intelligence_generation":
            if isinstance(call[1], dict):
                call[1].setdefault("prompt", prompt)
    return plan


def run_flow(image_path: Path, question: str, live_box: Any, preview_box: Any, result_box: Any, gpu_box: Any) -> None:
    log = "准备发送任务。"
    render_log(live_box, log)
    render_result(result_box, "")
    render_gpu(gpu_box)

    registry = SkillRegistry(SKILLS_DIR)
    prompt = build_prompt(registry, question, str(image_path), error_injection=False)
    router = RouterClient(api_url=ROUTER_API_URL, model=ROUTER_MODEL)

    raw_parts: List[str] = []
    log = append_log(log, "\n[router] 开始规划。")
    render_log(live_box, log)

    try:
        last_gpu = 0.0
        for event in router.stream_text(prompt, max_tokens=4096, temperature=0.2):
            text = event.get("text", "")
            if not text:
                continue
            raw_parts.append(text)
            log += text
            render_log(live_box, log)
            now = time.monotonic()
            if now - last_gpu > 1.0:
                render_gpu(gpu_box)
                last_gpu = now
    except Exception as exc:
        log = append_log(log, f"\n[错误] router 请求失败：{exc}")
        render_log(live_box, log)
        return

    raw_text = "".join(raw_parts)
    try:
        payload = extract_json_payload(raw_text)
        plan = inject_final_prompt(normalize_plan(payload), question)
        Path("outputs").mkdir(exist_ok=True)
        Path("outputs/router_last.json").write_text(
            json.dumps({"raw_text": raw_text, "payload": payload, "normalized_plan": plan}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception as exc:
        log = append_log(log, f"\n[错误] router 输出无法解析：{exc}")
        render_log(live_box, log)
        return

    log = append_log(log, "\n[执行] 规划解析完成，开始调用工具。")
    render_log(live_box, log)

    executor = ToolExecutor(models=DEFAULT_MODEL_POOL)
    final_text = ""
    try:
        for event in executor.execute_iter(plan, input_image=str(image_path)):
            render_gpu(gpu_box)
            index = event["index"]
            tool = event["tool"]
            result = event["result"]
            status = "完成" if result.get("ok") else "失败"
            log = append_log(log, f"\n[{index}] {tool} {status}")
            if result.get("text"):
                log = append_log(log, str(result["text"]))
            if result.get("error"):
                log = append_log(log, f"错误：{result['error']}")
            render_log(live_box, log)

            image_artifact = latest_image_artifact(result)
            if image_artifact is not None:
                preview_box.image(str(image_artifact), caption=f"{tool}: {image_artifact.name}", use_container_width=True)

            if tool == "intelligence_generation" and result.get("text"):
                final_text = str(result["text"])
                render_result(result_box, final_text)

            if not result.get("ok"):
                break
    except Exception as exc:
        log = append_log(log, f"\n[错误] 工具执行失败：{exc}")
        render_log(live_box, log)
        return

    if not final_text:
        render_result(result_box, "未生成最终结果。")
    render_gpu(gpu_box)


def main() -> None:
    st.set_page_config(page_title=APP_TITLE, layout="wide")
    css()

    if "prompt_text" not in st.session_state:
        st.session_state["prompt_text"] = PRESET_PROMPTS[0]

    left, right = st.columns([0.31, 0.69], gap="large")
    images = list_images()

    with left:
        st.title(APP_TITLE)
        st.markdown("<div class='panel-title'>选图</div>", unsafe_allow_html=True)
        if not images:
            st.error(f"未找到图片目录：{IMAGE_ROOT}")
            return
        selected = st.selectbox("选图", images, format_func=rel_label, label_visibility="collapsed")

        st.markdown("<div class='panel-title'>prompt</div>", unsafe_allow_html=True)
        preset_col, prompt_col = st.columns([0.32, 0.68], gap="small")
        with preset_col:
            st.selectbox(
                "预设",
                ["预设", *PRESET_PROMPTS],
                key="preset_prompt",
                label_visibility="collapsed",
                on_change=apply_preset,
            )
        with prompt_col:
            st.text_area("prompt", key="prompt_text", height=96, label_visibility="collapsed")

        run_clicked = st.button("运行", type="primary", use_container_width=True)
        st.markdown("<div class='panel-title'>实时输出</div>", unsafe_allow_html=True)
        live_box = st.empty()
        render_log(live_box, "等待运行。")

    with right:
        gpu_col, spacer_col = st.columns([0.26, 0.74])
        with gpu_col:
            st.markdown("<div class='panel-title'>GPU</div>", unsafe_allow_html=True)
            gpu_box = st.empty()
            render_gpu(gpu_box)
        with spacer_col:
            st.write("")

        st.markdown("<div class='panel-title'>预览</div>", unsafe_allow_html=True)
        preview_box = st.empty()
        preview_box.image(str(selected), caption=rel_label(selected), use_container_width=True)

        st.markdown("<div class='panel-title'>结果</div>", unsafe_allow_html=True)
        result_box = st.empty()
        render_result(result_box, "")

    if run_clicked:
        question = str(st.session_state.get("prompt_text") or "").strip()
        if not question:
            render_log(live_box, "请输入 prompt。")
            return
        run_flow(selected, question, live_box, preview_box, result_box, gpu_box)


if __name__ == "__main__":
    main()
