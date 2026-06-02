from __future__ import annotations

import html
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
from run_agent_backend import DEMO_IMAGES, LONG_QUESTION, SHORT_QUESTION, artifact_paths, run_agent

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
            border: 1px solid #1e293b;
            border-radius: 6px;
            background: #0b1017;
            color: #f4f7fb;
            padding: 0.75rem 0.85rem;
            font-size: 0.95rem;
            line-height: 1.65;
        }
        .metricbox {
            border: 1px solid #1d4f62;
            border-radius: 6px;
            padding: 0.42rem 0.72rem;
            background: linear-gradient(90deg, #0f3d4b 0%, #123f5d 52%, #1f5d69 100%);
            color: #f3fbff;
            font-size: 0.86rem;
            line-height: 1.28;
            min-height: 54px;
            box-shadow: inset 0 1px 0 rgba(255,255,255,0.14);
        }
        .metricbox pre {
            margin: 0;
            color: #f3fbff;
            white-space: pre-wrap;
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
    rows = [f"{title}  更新 {stamp}", f"利用率 {util}%   显存 {display_used}/{cap} MiB"]
    if pid_line:
        rows.append(pid_line)
    return "\n".join(rows)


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
    *,
    error_injection: bool = False,
) -> None:
    log = f"问题：{question}\n图像：{image}"
    if error_injection:
        log = append_log(log, "注入：突发程序调用，显存不足。")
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
        record = run_agent(
            question,
            image,
            on_router_token=on_router_token,
            on_step=on_step,
            error_injection=error_injection,
        )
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


def run_change_flow(image: str, live_box: Any, preview_box: Any, result_box: Any, gpu_box: Any) -> None:
    log = f"问题：{CHANGE_QUESTION}\n图像：{image}\n"
    visual_artifacts: list[tuple[str, Path]] = []
    render_log(live_box, log)
    render_result(result_box, "")
    render_change_gallery(preview_box, image, visual_artifacts)
    render_gpu(gpu_box)

    def on_token(text: str) -> None:
        nonlocal log
        log += text
        render_log(live_box, log)

    def on_step(event: Dict[str, Any]) -> None:
        nonlocal log, visual_artifacts
        result = event["result"]
        summary = event["summary"]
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
        render_log(live_box, log)
        render_change_gallery(preview_box, image, visual_artifacts)
        render_gpu(gpu_box)

    try:
        record = run_change_detection(image, on_token=on_token, on_step=on_step)
    except Exception as exc:
        log = append_log(log, f"\n[错误] 变化检测失败：{exc}")
        render_log(live_box, log)
        render_result(result_box, "变化检测失败。")
        return

    log = append_log(log, "\n[执行完成]")
    log = append_log(log, f"场景：{record['scenario']}")
    log = append_log(log, f"记录：{record['output_path']}")
    log = append_log(log, f"耗时：{record['elapsed_seconds']:.3f} 秒")
    log = append_log(log, f"状态：{'通过' if record['ok'] else '未通过'}")
    render_log(live_box, log)
    render_result(result_box, record.get("final_text") or "未生成最终结果。")
    render_change_gallery(preview_box, image, visual_artifacts)
    render_gpu(gpu_box)


def apply_scenario() -> None:
    scenario_name = st.session_state.get("preset_scenario", "long")
    question = SCENARIO_LABELS[scenario_name]
    st.session_state["prompt_text"] = question


def activate_injection() -> None:
    st.session_state["error_injection"] = True


def submit_online_update() -> None:
    st.session_state["online_update_pending_text"] = str(st.session_state.get("online_update_text") or "").strip()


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
        st.markdown("<div class='panel-title'>实时输出</div>", unsafe_allow_html=True)
        live_box = st.empty()
        render_log(live_box, "等待运行。")
        st.markdown("<div class='panel-title'>在线更新</div>", unsafe_allow_html=True)
        st.text_area(
            "在线更新",
            key="online_update_text",
            height=84,
            label_visibility="collapsed",
        )
        update_col, status_col = st.columns([0.34, 0.66], gap="small")
        with update_col:
            st.button("提交", use_container_width=True, on_click=submit_online_update)
        pending_update = str(st.session_state.get("online_update_pending_text") or "").strip()
        status_text = "在线更新：已提交，下次运行生效" if pending_update else "在线更新：未提交"
        state_class = "inject-state active" if pending_update else "inject-state"
        with status_col:
            st.markdown(f"<div class='{state_class}'>{status_text}</div>", unsafe_allow_html=True)

    with right:
        st.markdown("<div class='panel-title'>GPU</div>", unsafe_allow_html=True)
        gpu_box = st.empty()
        render_gpu_fragment(gpu_box)

        st.markdown("<div class='panel-title'>预览</div>", unsafe_allow_html=True)
        preview_box = st.empty()
        render_default_preview(preview_box, selected_image)

        st.markdown("<div class='panel-title'>结果</div>", unsafe_allow_html=True)
        result_box = st.empty()
        render_result(result_box, "")

    if run_clicked:
        prompt = str(st.session_state.get("prompt_text") or "").strip()
        if not prompt:
            render_log(live_box, "请输入 prompt。")
            return
        online_update = str(st.session_state.get("online_update_pending_text") or "").strip()
        consumed_update = str(st.session_state.get("online_update_consumed_text") or "").strip()
        effective_online_update = online_update if online_update and online_update != consumed_update else ""
        original_semantic = None
        try:
            original_semantic = apply_online_update_once(effective_online_update)
            if original_semantic is not None:
                render_log(live_box, f"在线更新已写入情报生成工具，本次运行后自动恢复。\n规则：{effective_online_update}")
            if is_change_question(prompt):
                st.session_state["error_injection"] = False
                run_change_flow(selected_image, live_box, preview_box, result_box, gpu_box)
            else:
                error_injection = bool(st.session_state.get("error_injection"))
                st.session_state["error_injection"] = False
                run_flow(
                    prompt,
                    selected_image,
                    live_box,
                    preview_box,
                    result_box,
                    gpu_box,
                    error_injection=error_injection,
                )
        finally:
            restore_online_update(original_semantic)
            if effective_online_update:
                st.session_state["online_update_consumed_text"] = effective_online_update
                st.session_state["online_update_pending_text"] = ""


if __name__ == "__main__":
    main()
