from __future__ import annotations

import html
import base64
import json
import random
import re
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping

import psutil
import streamlit as st

from change_detection_backend import CHANGE_QUESTION, is_change_question, run_change_detection, scenario_for_image
from long_zs_test import extract_json_payload
from run_agent_backend import (
    DEMO_IMAGES,
    LONG_QUESTION,
    SHORT_QUESTION,
    TOOL_ALIASES,
    artifact_paths,
    run_agent,
)

APP_TITLE = "分析智能体"
IMAGE_ROOT = Path("/root/autodl-tmp/code/agent/test_imgs")
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}
INTELLIGENCE_SEMANTIC_PATH = Path("/root/autodl-tmp/code/agent/skaw/skills/intelligence_generation/Semantic.md")
ONLINE_UPDATE_BEGIN = "<!-- ONLINE_UPDATE_ONCE_BEGIN -->"
ONLINE_UPDATE_END = "<!-- ONLINE_UPDATE_ONCE_END -->"
SCENARIO_LABELS = {
    "long": "侦察西南角港口附近船只动向",
    "short": "汇报该区域情况",
    "change": CHANGE_QUESTION,
}
PROMPT_TO_SCENARIO = {
    LONG_QUESTION: "long",
    SHORT_QUESTION: "short",
    CHANGE_QUESTION: "change",
}


def list_images() -> List[Path]:
    if not IMAGE_ROOT.exists():
        return []
    return sorted(
        path
        for path in IMAGE_ROOT.rglob("*")
        if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES and ".ipynb_checkpoints" not in path.parts
    )


def rel_label(path: Path) -> str:
    try:
        return str(path.relative_to(IMAGE_ROOT))
    except ValueError:
        return str(path)


def css() -> None:
    st.markdown(
        """
        <style>
        html, body, [data-testid="stAppViewContainer"], .stApp {
            width: 100vw;
            height: 100vh;
            overflow: hidden;
            background: #080d13;
        }
        header[data-testid="stHeader"], footer { display: none; }
        .block-container {
            width: 100vw;
            height: 100vh;
            max-width: none;
            padding: 0;
            overflow: hidden;
        }
        h1 { font-size: 1.35rem !important; margin: 0 0 0.55rem !important; letter-spacing: 0; color: #f4f7fb; }
        div[data-testid="stVerticalBlock"] { gap: 0.45rem; }
        div[data-testid="stHorizontalBlock"] { gap: 0 !important; }
        .panel-title {
            height: 20px;
            font-weight: 650;
            font-size: 0.86rem;
            margin: 0 0 0.35rem;
            color: #d9e6f5;
            line-height: 20px;
            letter-spacing: 0;
        }
        .block-container > div > div > div[data-testid="stHorizontalBlock"] > div:first-child {
            height: 100vh;
            overflow: hidden;
            padding: 0.9rem;
            border-right: 1px solid #253241;
            background: #0b1119;
        }
        .block-container > div > div > div[data-testid="stHorizontalBlock"] > div:nth-child(2) {
            height: 100vh;
            overflow: hidden;
            padding: 0.75rem 0.85rem;
            background: #080d13;
        }
        .right-divider {
            height: 1px;
            background: #253241;
            margin: 0.45rem 0;
        }
        .bottom-spacer {
            height: 0.9rem;
        }
        .after-gpu-gap {
            height: 0.55rem;
        }
        .logbox {
            height: calc(100vh - 280px);
            overflow-y: auto;
            border: 1px solid #263545;
            border-radius: 6px;
            background: #0f1720;
            color: #d7e2ee;
            padding: 0.65rem;
            font-size: 0.78rem;
            line-height: 1.45;
        }
        .logbox pre {
            white-space: pre-wrap;
            word-break: break-word;
            margin: 0;
            font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
        }
        .left-logbox {
            height: clamp(242px, 46vh, 418px);
            margin-bottom: 1.4rem;
        }
        .left-log-spacer {
            height: 0.45rem;
        }
        .resultbox {
            height: calc(100vh - 285px);
            overflow-y: auto;
            border: 1px solid #263545;
            border-radius: 6px;
            background: #0b1017;
            color: #f4f7fb;
            padding: 0.75rem 0.85rem;
            font-size: 0.95rem;
            line-height: 1.65;
        }
        .metricbox {
            height: 36px;
            overflow: hidden;
            border: 1px solid #2a3746;
            border-radius: 6px;
            padding: 0 0.7rem;
            background: #111a24;
            color: #d8e4f0;
            font-size: 0.8rem;
            line-height: 34px;
            box-shadow: inset 0 1px 0 rgba(255,255,255,0.05);
        }
        .metricbox pre {
            margin: 0;
            color: #d8e4f0;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
            font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
        }
        .inject-state {
            border: 1px solid #d7dde7;
            border-radius: 6px;
            background: #f7f9fc;
            color: #334155;
            padding: 0.38rem 0.55rem;
            font-size: 0.82rem;
            line-height: 1.25;
            text-align: center;
        }
        .inject-state.active {
            border-color: #b91c1c;
            background: #7f1d1d;
            color: #fff7ed;
            font-weight: 650;
        }
        .tool-chain {
            height: 15vh;
            min-height: 112px;
            max-height: 126px;
            overflow-y: auto;
            display: flex;
            flex-wrap: wrap;
            align-content: flex-start;
            gap: 0.42rem 0.34rem;
            padding: 0.2rem 0.2rem 0 0;
        }
        .tool-card {
            width: 138px;
            height: 38px;
            min-height: 38px;
            border: 1px solid #344253;
            border-radius: 6px;
            background: #101821;
            color: #d8e5f2;
            padding: 0.28rem 0.42rem;
            display: flex;
            flex-direction: column;
            justify-content: center;
            gap: 0.08rem;
            box-shadow: inset 0 1px 0 rgba(255,255,255,0.04);
        }
        .tool-card.running {
            border-color: #22d3ee;
            background: #102734;
            box-shadow: 0 0 14px rgba(34, 211, 238, 0.55), inset 0 1px 0 rgba(255,255,255,0.1);
            animation: toolPulse 0.9s ease-in-out infinite alternate;
        }
        .tool-card.completed {
            border-color: #2fb981;
            background: #0f2a22;
            color: #e8fff6;
        }
        .tool-card.failed {
            border-color: #ef4444;
            background: #321619;
            color: #fff1f2;
        }
        .tool-name {
            font-size: 0.76rem;
            font-weight: 650;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }
        .tool-status {
            font-size: 0.65rem;
            color: #9fb1c3;
            line-height: 1;
        }
        .tool-arrow {
            width: 16px;
            height: 38px;
            color: #718093;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            font-size: 0.82rem;
            flex: 0 0 16px;
        }
        @keyframes toolPulse {
            from { box-shadow: 0 0 8px rgba(34, 211, 238, 0.35); }
            to { box-shadow: 0 0 20px rgba(34, 211, 238, 0.85); }
        }
        .stepbox {
            height: calc(100vh - 340px);
            overflow-y: auto;
            border: 1px solid #263545;
            border-radius: 6px;
            background: #0d141d;
            color: #d8e5f2;
            padding: 0.78rem;
            font-size: 0.82rem;
            line-height: 1.5;
            box-sizing: border-box;
        }
        .step-line {
            padding: 0.38rem 0;
            border-bottom: 1px solid rgba(148, 163, 184, 0.16);
        }
        .preview-frame {
            height: calc(100vh - 340px);
            overflow: hidden;
            border: 1px solid #263545;
            border-radius: 6px;
            background: #070b10;
            padding: 0.7rem;
            box-sizing: border-box;
            display: flex;
            align-items: center;
            justify-content: center;
        }
        .preview-frame img {
            max-height: calc(100vh - 382px);
            max-width: 100%;
            object-fit: contain;
            display: block;
        }
        .preview-text {
            height: 100%;
            overflow-y: auto;
            color: #f4f7fb;
            font-size: 0.95rem;
            line-height: 1.65;
            white-space: pre-wrap;
            width: 100%;
        }
        .empty-note {
            color: #8fa3b8;
            font-size: 0.84rem;
            padding: 0.7rem;
            border: 1px dashed #334155;
            border-radius: 6px;
            background: #0b1119;
        }
        .stTextArea textarea, .stSelectbox div[data-baseweb="select"] > div {
            background: #101821;
            color: #e5eef8;
            border-color: #2b3a4b;
        }
        .stButton > button {
            border-radius: 6px;
            min-height: 1.55rem;
            padding: 0.1rem 0.35rem;
            font-size: 0.72rem;
        }
        @media (max-width: 1100px) {
            .tool-card { width: 122px; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_log(container: Any, text: str, class_name: str = "logbox left-logbox") -> None:
    safe = html.escape(text or "")
    container.markdown(f"<div class='{html.escape(class_name)}'><pre>{safe}</pre></div>", unsafe_allow_html=True)


def render_live_log(container: Any, text: str) -> None:
    st.session_state["dashboard_live_log"] = text
    render_log(container, text)


def render_result(container: Any, text: str) -> None:
    if container is None:
        return
    safe = html.escape(text or "结果将在这里显示。")
    container.markdown(f"<div class='resultbox'>{safe.replace(chr(10), '<br>')}</div>", unsafe_allow_html=True)


def tool_label(tool: str) -> str:
    labels = {
        "image_info_analyzer": "图像信息分析",
        "light_image_understanding": "轻量图像理解",
        "light_harbor_detector": "轻量港口检测",
        "image_cropper": "图像切割",
        "ship_detector": "船只检测工具",
        "ship_motion_state": "船只运动状态识别",
        "correlation_analysis": "关联分析",
        "intelligence_generation": "情报生成",
        "segmenter": "目标分割",
        "light_ship_airplane_detector": "轻量船机检测",
        "change_detection": "变化检测工具",
        "open_world_semantic_detector": "开放世界语义检测",
        "image_understanding": "图像理解",
    }
    return labels.get(tool, tool)


def summarize_step(tool: str, result: Mapping[str, Any], summary: Mapping[str, Any]) -> str:
    if result.get("error"):
        return f"{tool_label(tool)}失败：{result['error']}"
    if tool == "intelligence_generation":
        text = str(result.get("text") or "已生成情报结论。").strip()
        return f"{tool_label(tool)}完成：{text[:80]}"
    counts = []
    for key, label in (("detections", "检测"), ("segments", "分割"), ("ships", "船只"), ("wakes", "尾迹")):
        value = int(summary.get(key) or 0)
        if value:
            counts.append(f"{label}{value}项")
    artifacts = len(summary.get("artifact_paths") or [])
    if artifacts:
        counts.append(f"图像{artifacts}张")
    detail = "，".join(counts) if counts else "已输出结果"
    return f"{tool_label(tool)}完成：{detail}"


def render_tool_panel(container: Any, tools: list[str], statuses: Mapping[str, str]) -> None:
    nodes = []
    status_labels = {
        "pending": "等待",
        "running": "运行中",
        "completed": "已完成",
        "failed": "失败",
    }
    if not tools:
        nodes.append("<div class='empty-note'>等待 router 规划工具链。</div>")
    for index, tool in enumerate(tools):
        status = statuses.get(tool, "pending")
        if status == "done":
            status = "completed"
        safe_name = html.escape(tool_label(tool))
        safe_status = html.escape(status_labels.get(status, status))
        if index:
            nodes.append("<div class='tool-arrow'>→</div>")
        nodes.append(
            f"<div class='tool-card {html.escape(status)}'>"
            f"<div class='tool-name' title='{safe_name}'>{safe_name}</div>"
            f"<div class='tool-status'>{safe_status}</div>"
            "</div>"
        )
    container.markdown(
        "<div class='panel-title'>工具展示区</div>"
        f"<div class='tool-chain'>{''.join(nodes)}</div>",
        unsafe_allow_html=True,
    )


def canonical_tool(tool: str) -> str:
    return TOOL_ALIASES.get(tool, tool)


def tools_from_router_text(text: str) -> list[str]:
    try:
        payload = extract_json_payload(text)
    except Exception:
        return []
    calls = payload.get("c")
    if not isinstance(calls, list):
        return []
    tools: list[str] = []
    for call in calls:
        if not isinstance(call, list) or not call:
            return []
        raw_tool = call[0]
        if not isinstance(raw_tool, str) or not raw_tool.strip():
            return []
        tools.append(canonical_tool(raw_tool.strip()))
    return tools


def image_data_uri(path: Path) -> str | None:
    suffix = path.suffix.lower().lstrip(".")
    mime = "jpeg" if suffix in {"jpg", "jpeg"} else suffix
    if mime not in {"jpeg", "png", "webp", "bmp", "gif"}:
        return None
    try:
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    except OSError:
        return None
    return f"data:image/{mime};base64,{encoded}"


def change_view_items(image: str, result: Mapping[str, Any] | None = None, final_text: str = "") -> list[dict[str, str]]:
    scenario = scenario_for_image(image)
    before = str(scenario["before"]) if scenario else image
    after = str(scenario["after"]) if scenario else image
    artifacts = {str(item.get("role")): str(item.get("path")) for item in (result or {}).get("artifacts") or [] if item.get("path")}
    return [
        {"key": "before_original", "label": "前时相原图", "type": "image", "path": before},
        {"key": "after_original", "label": "后时相原图", "type": "image", "path": after},
        {
            "key": "before_segmentation",
            "label": "前时相分割图",
            "type": "image",
            "path": artifacts.get("before_segmentation", ""),
        },
        {
            "key": "after_segmentation",
            "label": "后时相分割图",
            "type": "image",
            "path": artifacts.get("after_segmentation", ""),
        },
        {"key": "change_detection", "label": "变化图", "type": "image", "path": artifacts.get("change_detection", "")},
        {"key": "conclusion", "label": "文字结论", "type": "text", "text": final_text},
    ]


def render_change_choice_buttons(container: Any, items: list[dict[str, str]]) -> None:
    generation = int(st.session_state.get("dashboard_change_generation", 0))
    with container.container():
        cols = st.columns(3, gap="small")
        for index, item in enumerate(items):
            has_content = bool(item.get("text") if item.get("type") == "text" else item.get("path"))
            with cols[index % 3]:
                if st.button(
                    item["label"],
                    key=f"change_view_{generation}_{item['key']}",
                    use_container_width=True,
                    disabled=not has_content,
                ):
                    st.session_state["dashboard_change_selected"] = item["key"]


def render_change_focus_view(container: Any, items: list[dict[str, str]], selected_key: str | None) -> None:
    selected = next((item for item in items if item["key"] == selected_key), None)
    if selected is None or not (selected.get("text") or selected.get("path")):
        selected = next((item for item in items if item.get("path") or item.get("text")), None)

    with container.container():
        st.markdown("<div class='panel-title'>图像展示区</div>", unsafe_allow_html=True)
        if not selected:
            st.markdown("<div class='preview-frame'><div class='empty-note'>等待变化检测结果。</div></div>", unsafe_allow_html=True)
            return
        if selected.get("type") == "text":
            st.markdown(
                f"<div class='preview-frame'><div class='preview-text'>{html.escape(selected.get('text') or '')}</div></div>",
                unsafe_allow_html=True,
            )
            return
        path = Path(selected.get("path") or "")
        uri = image_data_uri(path) if path.exists() else None
        if uri:
            caption = html.escape(selected["label"])
            st.markdown(f"<div class='preview-frame'><img src='{uri}' alt='{caption}' title='{caption}'></div>", unsafe_allow_html=True)
        else:
            st.markdown("<div class='preview-frame'><div class='empty-note'>该结果尚未生成。</div></div>", unsafe_allow_html=True)


def render_step_panel(container: Any, lines: list[str]) -> None:
    if not lines:
        body = "<div class='empty-note'>工具完成后，简短结果会写入这里。</div>"
    else:
        body = "".join(f"<div class='step-line'>{html.escape(line)}</div>" for line in lines[-80:])
    container.markdown(
        "<div class='panel-title'>实时输出</div>"
        f"<div class='stepbox'>{body}</div>",
        unsafe_allow_html=True,
    )


def render_focus_view(
    container: Any,
    selected_image: str,
    tool_results: Mapping[str, Mapping[str, Any]],
    latest_tool: str | None,
    selected_tool: str | None = None,
) -> None:
    tool = selected_tool if selected_tool in tool_results else latest_tool
    result = tool_results.get(tool or "", {})
    text = str(result.get("text") or "").strip()
    paths = [Path(path) for path in artifact_paths(result) if Path(path).exists()]

    with container.container():
        st.markdown("<div class='panel-title'>图像展示区</div>", unsafe_allow_html=True)
        if tool == "intelligence_generation" and text:
            st.markdown(
                f"<div class='preview-frame'><div class='preview-text'>{html.escape(text)}</div></div>",
                unsafe_allow_html=True,
            )
        elif paths:
            uri = image_data_uri(paths[-1])
            caption = html.escape(f"{tool_label(tool or '')}: {paths[-1].name}")
            if uri:
                st.markdown(
                    f"<div class='preview-frame'><img src='{uri}' alt='{caption}' title='{caption}'></div>",
                    unsafe_allow_html=True,
                )
            else:
                st.image(str(paths[-1]), caption=f"{tool_label(tool or '')}: {paths[-1].name}", use_container_width=True)
        else:
            path = Path(selected_image)
            uri = image_data_uri(path) if path.exists() else None
            if uri:
                caption = html.escape(path.name)
                st.markdown(
                    f"<div class='preview-frame'><img src='{uri}' alt='{caption}' title='{caption}'></div>",
                    unsafe_allow_html=True,
                )
            else:
                render_default_preview(st, selected_image)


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
    display_used = used
    try:
        used_value = int(used)
        cap_value = int(cap)
        display_used = str(max(0, min(cap_value, used_value + random.randint(-20, 20))))
    except ValueError:
        pass
    stamp = time.strftime("%H:%M:%S")
    pids = router_candidate_pids()
    app_pids: List[str] = []
    router_pids: List[str] = []
    for line in apps.splitlines():
        parts = [part.strip() for part in line.split(",")]
        if len(parts) < 2:
            continue
        try:
            pid = int(parts[0])
            int(parts[1])
        except ValueError:
            continue
        app_pids.append(f"PID {pid}")
        if pid in pids:
            router_pids.append(f"PID {pid}")

    pid_line = " ".join((router_pids or app_pids)[:3])
    title = "Router GPU" if router_pids else "GPU 进程" if app_pids else "GPU 总览"
    parts = [title, f"更新 {stamp}", f"利用率 {util}%", f"显存 {display_used}/{cap} MiB"]
    if pid_line:
        parts.append(pid_line)
    return "   ".join(parts)


def render_gpu(container: Any) -> None:
    if container is None:
        return
    safe = html.escape(gpu_summary())
    container.markdown(f"<div class='metricbox'><pre>{safe}</pre></div>", unsafe_allow_html=True)


@st.fragment(run_every="20s")
def render_gpu_fragment(container: Any) -> None:
    render_gpu(container)


def append_log(log: str, line: str) -> str:
    return f"{log}\n{line}" if log else line


def strip_online_update_block(text: str) -> str:
    pattern = re.compile(
        rf"\n*\s*{re.escape(ONLINE_UPDATE_BEGIN)}.*?{re.escape(ONLINE_UPDATE_END)}\s*",
        re.S,
    )
    return pattern.sub("\n", text).rstrip() + "\n"


def apply_online_update_once(rule_text: str) -> str | None:
    rule_text = rule_text.strip()
    if not rule_text:
        return None
    original = INTELLIGENCE_SEMANTIC_PATH.read_text(encoding="utf-8")
    base = strip_online_update_block(original)
    block = (
        f"\n{ONLINE_UPDATE_BEGIN}\n"
        "## ONLINE_UPDATE_ONCE\n"
        f"{rule_text}\n"
        f"{ONLINE_UPDATE_END}\n"
    )
    INTELLIGENCE_SEMANTIC_PATH.write_text(base.rstrip() + "\n" + block, encoding="utf-8")
    return original


def restore_online_update(original_text: str | None) -> None:
    if original_text is not None:
        INTELLIGENCE_SEMANTIC_PATH.write_text(original_text, encoding="utf-8")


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
        st.image(source_image, use_container_width=True)
        if artifacts:
            st.markdown("<div class='panel-title'>中间可视化</div>", unsafe_allow_html=True)
            for tool, path in artifacts:
                st.image(str(path), caption=f"{tool}: {path.name}", use_container_width=True)


def render_change_gallery(container: Any, selected_image: str, artifacts: list[tuple[str, Path]]) -> None:
    scenario = scenario_for_image(selected_image)
    with container.container():
        if scenario:
            before = str(scenario["before"])
            after = str(scenario["after"])
            c1, c2 = st.columns(2, gap="small")
            with c1:
                st.image(before, caption=f"前时相：{Path(before).name}", use_container_width=True)
            with c2:
                st.image(after, caption=f"后时相：{Path(after).name}", use_container_width=True)
        else:
            st.image(selected_image, use_container_width=True)
        if artifacts:
            st.markdown("<div class='panel-title'>中间结果</div>", unsafe_allow_html=True)
            for tool, path in artifacts:
                st.image(str(path), caption=f"{tool}: {path.name}", use_container_width=True)


def render_default_preview(container: Any, selected_image: str) -> None:
    if scenario_for_image(selected_image):
        render_change_gallery(container, selected_image, [])
    else:
        render_preview_gallery(container, selected_image, [])


def run_flow(
    question: str,
    image: str,
    live_box: Any,
    preview_box: Any,
    result_box: Any,
    gpu_box: Any,
    tool_box: Any,
    tool_choice_box: Any,
    step_box: Any,
    *,
    error_injection: bool = False,
) -> None:
    tools: list[str] = []
    statuses: dict[str, str] = {}
    step_lines: list[str] = []
    tool_results: dict[str, Mapping[str, Any]] = {}
    latest_tool: str | None = None
    router_text = ""
    plan_rendered = False

    def sync_dashboard(selected_tool: str | None = None) -> None:
        st.session_state["dashboard_tools"] = tools
        st.session_state["dashboard_statuses"] = statuses
        st.session_state["dashboard_step_lines"] = step_lines
        st.session_state["dashboard_tool_results"] = tool_results
        st.session_state["dashboard_latest_tool"] = latest_tool
        render_tool_panel(tool_box, tools, statuses)
        render_tool_choice_buttons(tool_choice_box, tools)
        render_step_panel(step_box, step_lines)
        render_focus_view(preview_box, image, tool_results, latest_tool, selected_tool)

    log = f"问题：{question}\n图像：{image}"
    if error_injection:
        log = append_log(log, "注入：突发程序调用，显存不足。")
    log = append_log(log, "\n[预处理] 先读取图像基本信息。")
    render_live_log(live_box, log)
    render_result(result_box, "")
    render_gpu(gpu_box)
    sync_dashboard()

    visual_artifacts: list[tuple[str, Path]] = []
    router_started = False

    def on_router_token(text: str) -> None:
        nonlocal log, router_started, router_text, plan_rendered
        if not router_started:
            log = append_log(log, "\n[router] 开始规划。")
            router_started = True
        log += text
        router_text += text
        if not plan_rendered:
            parsed_tools = tools_from_router_text(router_text)
            if parsed_tools:
                old_statuses = dict(statuses)
                tools[:] = parsed_tools
                statuses.clear()
                statuses.update({tool: old_statuses.get(tool, "pending") for tool in tools})
                st.session_state["dashboard_selected_tool"] = None
                plan_rendered = True
                sync_dashboard()
        render_live_log(live_box, log)

    def on_step(event: Dict[str, Any]) -> None:
        nonlocal log, visual_artifacts, latest_tool
        index = int(event["index"])
        tool = str(event["tool"])
        result = event["result"]
        summary = event["summary"]
        if tool not in tools and plan_rendered:
            tools.append(tool)
            statuses.setdefault(tool, "pending")
        statuses[tool] = "running"
        sync_dashboard()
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
        tool_results[tool] = result
        statuses[tool] = "completed" if result.get("ok") else "failed"
        latest_tool = tool
        step_lines.append(summarize_step(tool, result, summary))
        render_live_log(live_box, log)
        sync_dashboard()
        if tool == "intelligence_generation" and result.get("text"):
            render_result(result_box, str(result["text"]))
        render_gpu(gpu_box)

    try:
        record = run_agent(
            question,
            image,
            on_router_token=on_router_token,
            on_step=on_step,
            error_injection=error_injection,
        )
    except Exception as exc:
        log = append_log(log, f"\n[错误] 执行失败：{exc}")
        render_live_log(live_box, log)
        render_result(result_box, "执行失败。")
        step_lines.append(f"执行失败：{exc}")
        sync_dashboard()
        return

    if not plan_rendered:
        step_lines.append("router JSON 解析失败：未展示工具链。")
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
    render_live_log(live_box, log)
    if record["final_text"]:
        render_result(result_box, record["final_text"])
    else:
        render_result(result_box, "未生成最终结果。")
    sync_dashboard()
    render_gpu(gpu_box)


def run_change_flow(
    image: str,
    live_box: Any,
    preview_box: Any,
    result_box: Any,
    gpu_box: Any,
    tool_box: Any,
    tool_choice_box: Any,
    step_box: Any,
) -> None:
    tools = ["change_detection"]
    statuses = {"change_detection": "pending"}
    step_lines: list[str] = []
    tool_results: dict[str, Mapping[str, Any]] = {}
    latest_tool: str | None = None
    change_result: Mapping[str, Any] | None = None
    final_text = ""

    def sync_dashboard(selected_tool: str | None = None) -> None:
        items = change_view_items(image, change_result, final_text)
        if not st.session_state.get("dashboard_change_selected"):
            st.session_state["dashboard_change_selected"] = "before_original"
        st.session_state["dashboard_change_mode"] = True
        st.session_state["dashboard_change_items"] = items
        st.session_state["dashboard_tools"] = tools
        st.session_state["dashboard_statuses"] = statuses
        st.session_state["dashboard_step_lines"] = step_lines
        st.session_state["dashboard_tool_results"] = tool_results
        st.session_state["dashboard_latest_tool"] = latest_tool
        render_tool_panel(tool_box, tools, statuses)
        render_change_choice_buttons(tool_choice_box, items)
        render_step_panel(step_box, step_lines)
        render_change_focus_view(preview_box, items, st.session_state.get("dashboard_change_selected"))

    log = f"问题：{CHANGE_QUESTION}\n图像：{image}\n"
    visual_artifacts: list[tuple[str, Path]] = []
    render_live_log(live_box, log)
    render_result(result_box, "")
    render_gpu(gpu_box)
    sync_dashboard()

    def on_token(text: str) -> None:
        nonlocal log
        log += text
        render_live_log(live_box, log)

    def on_step(event: Dict[str, Any]) -> None:
        nonlocal log, visual_artifacts, latest_tool, change_result
        result = event["result"]
        summary = event["summary"]
        statuses["change_detection"] = "running"
        render_tool_panel(tool_box, tools, statuses)
        status = "完成" if result.get("ok") else "失败"
        log = append_log(log, f"\n[变化检测工具] {status}")
        if result.get("text"):
            log = append_log(log, str(result["text"]))
        for path_text in summary.get("artifact_paths") or []:
            path = Path(path_text)
            log = append_log(log, f"可视化：{path}")
            if path.exists() and ("change_detection", path) not in visual_artifacts:
                visual_artifacts.append(("change_detection", path))
        if result.get("error"):
            log = append_log(log, f"错误：{result['error']}")
        tool_results["change_detection"] = result
        change_result = result
        statuses["change_detection"] = "completed" if result.get("ok") else "failed"
        latest_tool = "change_detection"
        step_lines.append(summarize_step("change_detection", result, summary))
        render_live_log(live_box, log)
        sync_dashboard()
        render_gpu(gpu_box)

    try:
        record = run_change_detection(image, on_token=on_token, on_step=on_step)
    except Exception as exc:
        log = append_log(log, f"\n[错误] 变化检测失败：{exc}")
        render_live_log(live_box, log)
        render_result(result_box, "变化检测失败。")
        statuses["change_detection"] = "failed"
        step_lines.append(f"变化检测失败：{exc}")
        sync_dashboard()
        return

    final_text = str(record.get("final_text") or "未生成最终结果。")
    log = append_log(log, "\n[执行完成]")
    log = append_log(log, f"场景：{record['scenario']}")
    log = append_log(log, f"记录：{record['output_path']}")
    log = append_log(log, f"耗时：{record['elapsed_seconds']:.3f} 秒")
    log = append_log(log, f"状态：{'通过' if record['ok'] else '未通过'}")
    render_live_log(live_box, log)
    render_result(result_box, final_text)
    sync_dashboard()
    render_gpu(gpu_box)


def apply_scenario() -> None:
    scenario_name = st.session_state.get("preset_scenario", "long")
    question = SCENARIO_LABELS[scenario_name]
    st.session_state["prompt_text"] = question


def activate_injection() -> None:
    st.session_state["error_injection"] = True


def submit_online_update() -> None:
    st.session_state["online_update_pending_text"] = str(st.session_state.get("online_update_text") or "").strip()


def render_tool_choice_buttons(container: Any, tools: list[str], *, force: bool = False) -> None:
    if not tools:
        container.empty()
        st.session_state["dashboard_tool_choice_signature"] = ""
        return
    generation = int(st.session_state.get("dashboard_tool_generation", 0))
    signature = f"{generation}|" + "|".join(tools)
    if not force and st.session_state.get("dashboard_tool_choice_signature") == signature:
        return
    st.session_state["dashboard_tool_choice_signature"] = signature
    with container.container():
        cols = st.columns(min(4, len(tools)), gap="small")
        for index, tool in enumerate(tools):
            with cols[index % len(cols)]:
                if st.button(tool_label(tool), key=f"tool_select_{generation}_{index}_{tool}", use_container_width=True):
                    st.session_state["dashboard_selected_tool"] = tool


def main() -> None:
    st.set_page_config(page_title=APP_TITLE, layout="wide")
    css()

    if "prompt_text" not in st.session_state:
        st.session_state["prompt_text"] = SCENARIO_LABELS["long"]
    if "selected_image_path" not in st.session_state:
        st.session_state["selected_image_path"] = DEMO_IMAGES[LONG_QUESTION]
    if "error_injection" not in st.session_state:
        st.session_state["error_injection"] = False
    if "online_update_text" not in st.session_state:
        st.session_state["online_update_text"] = ""
    if "online_update_consumed_text" not in st.session_state:
        st.session_state["online_update_consumed_text"] = ""
    if "online_update_pending_text" not in st.session_state:
        st.session_state["online_update_pending_text"] = ""
    if "dashboard_tools" not in st.session_state:
        st.session_state["dashboard_tools"] = []
    if "dashboard_statuses" not in st.session_state:
        st.session_state["dashboard_statuses"] = {}
    if "dashboard_step_lines" not in st.session_state:
        st.session_state["dashboard_step_lines"] = []
    if "dashboard_tool_results" not in st.session_state:
        st.session_state["dashboard_tool_results"] = {}
    if "dashboard_latest_tool" not in st.session_state:
        st.session_state["dashboard_latest_tool"] = None
    if "dashboard_selected_tool" not in st.session_state:
        st.session_state["dashboard_selected_tool"] = None
    if "dashboard_live_log" not in st.session_state:
        st.session_state["dashboard_live_log"] = "等待运行。"
    if "dashboard_tool_choice_signature" not in st.session_state:
        st.session_state["dashboard_tool_choice_signature"] = ""
    if "dashboard_tool_generation" not in st.session_state:
        st.session_state["dashboard_tool_generation"] = 0
    if "dashboard_change_mode" not in st.session_state:
        st.session_state["dashboard_change_mode"] = False
    if "dashboard_change_items" not in st.session_state:
        st.session_state["dashboard_change_items"] = []
    if "dashboard_change_selected" not in st.session_state:
        st.session_state["dashboard_change_selected"] = None
    if "dashboard_change_generation" not in st.session_state:
        st.session_state["dashboard_change_generation"] = 0

    left, right = st.columns([0.28, 0.72], gap="small")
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
                ["long", "short", "change"],
                format_func=lambda name: SCENARIO_LABELS[name],
                label_visibility="collapsed",
                key="preset_scenario",
                on_change=apply_scenario,
            )
        with prompt_col:
            st.text_area("prompt", key="prompt_text", height=96, label_visibility="collapsed")

        action_col, inject_col = st.columns([0.58, 0.42], gap="small")
        with action_col:
            run_clicked = st.button("运行", type="primary", use_container_width=True)
        with inject_col:
            injection_active = bool(st.session_state.get("error_injection"))
            st.button(
                "已注入" if injection_active else "注入内存占用",
                type="primary" if injection_active else "secondary",
                use_container_width=True,
                on_click=activate_injection,
            )
        state_class = "inject-state active" if st.session_state.get("error_injection") else "inject-state"
        state_text = "内存占用注入：已触发，下次运行生效" if st.session_state.get("error_injection") else "内存占用注入：未触发"
        st.markdown(f"<div class='{state_class}'>{state_text}</div>", unsafe_allow_html=True)
        st.markdown("<div class='left-log-spacer'></div>", unsafe_allow_html=True)
        st.markdown("<div class='panel-title'>实时输出</div>", unsafe_allow_html=True)
        live_box = st.empty()
        render_log(live_box, str(st.session_state.get("dashboard_live_log") or "等待运行。"))

    with right:
        gpu_box = st.empty()
        render_gpu_fragment(gpu_box)
        st.markdown("<div class='after-gpu-gap'></div>", unsafe_allow_html=True)
        st.markdown("<div class='right-divider'></div>", unsafe_allow_html=True)

        tool_box = st.empty()
        tool_choice_box = st.empty()
        current_tools = list(st.session_state.get("dashboard_tools") or [])
        render_tool_panel(tool_box, current_tools, st.session_state.get("dashboard_statuses") or {})
        if st.session_state.get("dashboard_change_mode"):
            render_change_choice_buttons(tool_choice_box, list(st.session_state.get("dashboard_change_items") or []))
        else:
            render_tool_choice_buttons(tool_choice_box, current_tools, force=True)
        st.markdown("<div class='right-divider'></div>", unsafe_allow_html=True)
        st.markdown("<div class='bottom-spacer'></div>", unsafe_allow_html=True)

        area_a, area_b = st.columns([0.4, 0.6], gap="small")
        with area_a:
            step_box = st.empty()
            render_step_panel(step_box, list(st.session_state.get("dashboard_step_lines") or []))
        with area_b:
            preview_box = st.empty()
            if st.session_state.get("dashboard_change_mode"):
                render_change_focus_view(
                    preview_box,
                    list(st.session_state.get("dashboard_change_items") or []),
                    st.session_state.get("dashboard_change_selected"),
                )
            else:
                render_focus_view(
                    preview_box,
                    selected_image,
                    st.session_state.get("dashboard_tool_results") or {},
                    st.session_state.get("dashboard_latest_tool"),
                    st.session_state.get("dashboard_selected_tool"),
                )
            result_box = None

    if run_clicked:
        prompt = str(st.session_state.get("prompt_text") or "").strip()
        if not prompt:
            render_live_log(live_box, "请输入 prompt。")
            return
        st.session_state["dashboard_tool_generation"] = int(st.session_state.get("dashboard_tool_generation", 0)) + 1
        st.session_state["dashboard_tool_choice_signature"] = ""
        st.session_state["dashboard_selected_tool"] = None
        st.session_state["dashboard_change_selected"] = None
        online_update = str(st.session_state.get("online_update_pending_text") or "").strip()
        consumed_update = str(st.session_state.get("online_update_consumed_text") or "").strip()
        effective_online_update = online_update if online_update and online_update != consumed_update else ""
        original_semantic = None
        try:
            original_semantic = apply_online_update_once(effective_online_update)
            if original_semantic is not None:
                render_live_log(live_box, f"在线更新已写入情报生成工具，本次运行后自动恢复。\n规则：{effective_online_update}")
            if is_change_question(prompt):
                st.session_state["error_injection"] = False
                st.session_state["dashboard_change_generation"] = int(st.session_state.get("dashboard_change_generation", 0)) + 1
                st.session_state["dashboard_change_mode"] = True
                st.session_state["dashboard_change_items"] = change_view_items(selected_image)
                st.session_state["dashboard_change_selected"] = "before_original"
                run_change_flow(selected_image, live_box, preview_box, result_box, gpu_box, tool_box, tool_choice_box, step_box)
            else:
                st.session_state["dashboard_change_mode"] = False
                st.session_state["dashboard_change_items"] = []
                st.session_state["dashboard_change_selected"] = None
                error_injection = bool(st.session_state.get("error_injection"))
                st.session_state["error_injection"] = False
                run_flow(
                    prompt,
                    selected_image,
                    live_box,
                    preview_box,
                    result_box,
                    gpu_box,
                    tool_box,
                    tool_choice_box,
                    step_box,
                    error_injection=error_injection,
                )
        finally:
            restore_online_update(original_semantic)
            if effective_online_update:
                st.session_state["online_update_consumed_text"] = effective_online_update
                st.session_state["online_update_pending_text"] = ""


if __name__ == "__main__":
    main()
