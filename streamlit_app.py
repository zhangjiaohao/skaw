from __future__ import annotations

import html
import json
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping

import psutil
import streamlit as st

from run_agent_backend import DEMO_IMAGES, LONG_QUESTION, SHORT_QUESTION, artifact_paths, run_agent

APP_TITLE = "分析智能体"
IMAGE_ROOT = Path("/root/autodl-tmp/code/agent/test_imgs")
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}
SCENARIO_LABELS = {
    "long": "侦察西南角港口附近船只动向",
    "short": "汇报该区域情况",
}
PROMPT_TO_SCENARIO = {
    LONG_QUESTION: "long",
    SHORT_QUESTION: "short",
}


def list_images() -> List[Path]:
    if not IMAGE_ROOT.exists():
        return []
    return sorted(path for path in IMAGE_ROOT.rglob("*") if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES)


def rel_label(path: Path) -> str:
    try:
        return str(path.relative_to(IMAGE_ROOT))
    except ValueError:
        return str(path)


def css() -> None:
    st.markdown(
        """
        <style>
        .block-container { padding-top: 2.35rem; padding-bottom: 1.5rem; max-width: 1480px; }
        h1 { font-size: 1.7rem !important; margin-bottom: 0.7rem !important; letter-spacing: 0; }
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
        .logbox pre {
            white-space: pre-wrap;
            word-break: break-word;
            margin: 0;
            font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
        }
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
            color: #111827;
            font-size: 0.88rem;
            line-height: 1.45;
            min-height: 74px;
        }
        .metricbox pre { margin: 0; color: #111827; white-space: pre-wrap; }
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
    total = run_nvidia_smi(
        [
            "--query-gpu=utilization.gpu,memory.used,memory.total",
            "--format=csv,noheader,nounits",
        ]
    )
    apps = run_nvidia_smi(
        [
            "--query-compute-apps=pid,used_memory",
            "--format=csv,noheader,nounits",
        ]
    )
    if not total:
        return "GPU\n未检测到 nvidia-smi"

    util, used, cap = [part.strip() for part in total.splitlines()[0].split(",")[:3]]
    pids = router_candidate_pids()
    app_lines: List[str] = []
    router_lines: List[str] = []
    for line in apps.splitlines():
        parts = [part.strip() for part in line.split(",")]
        if len(parts) < 2:
            continue
        try:
            pid = int(parts[0])
            if len(parts) == 2:
                name = ""
                mem = int(parts[1])
            else:
                name = parts[1]
                mem = int(parts[2])
        except ValueError:
            continue
        app_lines.append(f"PID {pid} {name or '[unknown]'}: {mem} MiB")
        if pid in pids:
            router_lines.append(f"PID {pid} {name or '[unknown]'}: {mem} MiB")

    if router_lines:
        return "Router GPU\n" + "\n".join(router_lines[:2])
    if app_lines:
        return f"GPU 进程\n利用率 {util}%\n显存 {used}/{cap} MiB\n" + "\n".join(app_lines[:2])
    return f"GPU 总览\n利用率 {util}%\n显存 {used}/{cap} MiB"


def render_gpu(container: Any) -> None:
    safe = html.escape(gpu_summary())
    container.markdown(f"<div class='metricbox'><pre>{safe}</pre></div>", unsafe_allow_html=True)


def append_log(log: str, line: str) -> str:
    return f"{log}\n{line}" if log else line


def latest_image_artifact(result: Mapping[str, Any]) -> Path | None:
    for path_text in artifact_paths(result):
        path = Path(path_text)
        if path.exists():
            return path
    return None


def render_plan(log: str, plan: Mapping[str, Any]) -> str:
    log = append_log(log, "[流程]")
    for index, call in enumerate(plan.get("c", []), start=1):
        if isinstance(call, list) and call:
            log = append_log(log, f"{index}. {call[0]}")
    return log


def render_preview_gallery(container: Any, source_image: str, artifacts: list[tuple[str, Path]]) -> None:
    with container.container():
        st.image(source_image, caption=f"输入图像：{Path(source_image).name}", use_container_width=True)
        if artifacts:
            st.markdown("<div class='panel-title'>中间可视化</div>", unsafe_allow_html=True)
            for tool, path in artifacts:
                st.image(str(path), caption=f"{tool}: {path.name}", use_container_width=True)


def run_flow(question: str, image: str, live_box: Any, preview_box: Any, result_box: Any, gpu_box: Any) -> None:
    log = f"问题：{question}\n图像：{image}"
    log = append_log(log, "\n[预处理] 先读取图像基本信息。")
    render_log(live_box, log)
    render_result(result_box, "")
    render_gpu(gpu_box)

    visual_artifacts: list[tuple[str, Path]] = []
    router_started = False
    render_preview_gallery(preview_box, image, visual_artifacts)

    def on_router_token(text: str) -> None:
        nonlocal log, router_started
        if not router_started:
            log = append_log(log, "\n[router] 开始规划。")
            router_started = True
        log += text
        render_log(live_box, log)

    def on_step(event: Dict[str, Any]) -> None:
        nonlocal log, visual_artifacts
        index = int(event["index"])
        tool = str(event["tool"])
        result = event["result"]
        summary = event["summary"]
        status = "完成" if result.get("ok") else "失败"
        if event.get("preprocess"):
            prefix = "[预处理]"
        elif event.get("cached"):
            prefix = f"[{index}]"
            status = f"{status}（复用预处理结果）"
        else:
            prefix = f"[{index}]"
        log = append_log(log, f"\n{prefix} {tool} {status}")
        if result.get("text"):
            log = append_log(log, str(result["text"]))
        for path_text in summary.get("artifact_paths") or []:
            path = Path(path_text)
            log = append_log(log, f"可视化：{path}")
            if path.exists() and (tool, path) not in visual_artifacts:
                visual_artifacts.append((tool, path))
        if result.get("error"):
            log = append_log(log, f"错误：{result['error']}")
        render_log(live_box, log)
        render_preview_gallery(preview_box, image, visual_artifacts)
        if tool == "intelligence_generation" and result.get("text"):
            render_result(result_box, str(result["text"]))
        render_gpu(gpu_box)

    try:
        record = run_agent(question, image, on_router_token=on_router_token, on_step=on_step)
    except Exception as exc:
        log = append_log(log, f"\n[错误] 执行失败：{exc}")
        render_log(live_box, log)
        render_result(result_box, "执行失败。")
        return

    log = append_log(log, "\n[执行完成]")
    log = append_log(log, render_plan("", record["plan"]).strip())
    if record["visual_errors"]:
        log = append_log(log, "\n[可视化检查]")
        for error in record["visual_errors"]:
            log = append_log(log, error)
    log = append_log(log, f"\n规划来源：{record['planner_source']}")
    log = append_log(log, f"记录：{record['output_path']}")
    log = append_log(log, f"耗时：{record['elapsed_seconds']:.3f} 秒")
    log = append_log(log, f"状态：{'通过' if record['ok'] else '未通过'}")
    render_log(live_box, log)
    if record["final_text"]:
        render_result(result_box, record["final_text"])
    else:
        render_result(result_box, "未生成最终结果。")
    render_preview_gallery(preview_box, image, visual_artifacts)
    render_gpu(gpu_box)


def apply_scenario() -> None:
    scenario_name = st.session_state.get("preset_scenario", "long")
    question = SCENARIO_LABELS[scenario_name]
    st.session_state["prompt_text"] = question
    st.session_state["selected_image_path"] = DEMO_IMAGES[question]


def main() -> None:
    st.set_page_config(page_title=APP_TITLE, layout="wide")
    css()

    if "prompt_text" not in st.session_state:
        st.session_state["prompt_text"] = SCENARIO_LABELS["long"]
    if "selected_image_path" not in st.session_state:
        st.session_state["selected_image_path"] = DEMO_IMAGES[LONG_QUESTION]

    left, right = st.columns([0.31, 0.69], gap="large")
    image_options = [str(path) for path in list_images()]
    if st.session_state["selected_image_path"] not in image_options:
        image_options.insert(0, st.session_state["selected_image_path"])

    with left:
        st.title(APP_TITLE)
        st.markdown("<div class='panel-title'>选图</div>", unsafe_allow_html=True)
        if not image_options:
            st.error(f"未找到图片目录：{IMAGE_ROOT}")
            return
        selected_image = st.selectbox(
            "选图",
            image_options,
            key="selected_image_path",
            format_func=lambda value: rel_label(Path(value)),
            label_visibility="collapsed",
        )

        st.markdown("<div class='panel-title'>prompt</div>", unsafe_allow_html=True)
        preset_col, prompt_col = st.columns([0.32, 0.68], gap="small")
        with preset_col:
            st.selectbox(
                "预设",
                ["long", "short"],
                format_func=lambda name: SCENARIO_LABELS[name],
                label_visibility="collapsed",
                key="preset_scenario",
                on_change=apply_scenario,
            )
        with prompt_col:
            st.text_area("prompt", key="prompt_text", height=96, label_visibility="collapsed")

        run_clicked = st.button("运行", type="primary", use_container_width=True)
        st.markdown("<div class='panel-title'>实时输出</div>", unsafe_allow_html=True)
        live_box = st.empty()
        render_log(live_box, "等待运行。")

    with right:
        gpu_col, _spacer_col = st.columns([0.26, 0.74])
        with gpu_col:
            st.markdown("<div class='panel-title'>GPU</div>", unsafe_allow_html=True)
            gpu_box = st.empty()
            render_gpu(gpu_box)

        st.markdown("<div class='panel-title'>预览</div>", unsafe_allow_html=True)
        preview_box = st.empty()
        render_preview_gallery(preview_box, selected_image, [])

        st.markdown("<div class='panel-title'>结果</div>", unsafe_allow_html=True)
        result_box = st.empty()
        render_result(result_box, "")

    if run_clicked:
        prompt = str(st.session_state.get("prompt_text") or "").strip()
        if not prompt:
            render_log(live_box, "请输入 prompt。")
            return
        run_flow(prompt, selected_image, live_box, preview_box, result_box, gpu_box)


if __name__ == "__main__":
    main()
