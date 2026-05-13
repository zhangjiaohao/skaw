"""
MiSKWA 前端界面 - Streamlit 应用
提供可视化工具调用链展示
"""

import streamlit as st
import sys
from pathlib import Path
from typing import List, Dict, Any, Optional
import re
import time

project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from zs_router import (
    TOOL_DISPLAY_NAMES, CHINESE_TO_CANONICAL, TOOL_ALIAS_MAP, KNOWN_TOOLS,
    SCENARIOS, load_skill_knowledge, build_system_prompt, build_rethink_prompt,
    build_replan_prompt, extract_tools, display_tools, call_llm, create_client,
    check_server, count_tools, verify, print_llm_output
)

# ── 工具颜色配置 ──────────────────────────────────────────────

TOOL_COLORS = {
    "image_understanding": {"bg": "#4A90D9", "border": "#2E5C8A", "text": "#FFFFFF", "icon": "🔍"},
    "segment_by_point": {"bg": "#9B59B6", "border": "#6C3483", "text": "#FFFFFF", "icon": "✂️"},
    "segment_by_box": {"bg": "#9B59B6", "border": "#6C3483", "text": "#FFFFFF", "icon": "✂️"},
    "locate_feature": {"bg": "#E67E22", "border": "#B05A00", "text": "#FFFFFF", "icon": "🎯"},
    "detect_closed_set": {"bg": "#27AE60", "border": "#1E8449", "text": "#FFFFFF", "icon": "🔎"},
}

DETECT_SUBTYPE_COLORS = {
    "飞机": "#27AE60", "车辆": "#2ECC71", "船只": "#58D68D",
    "桥梁": "#82E0AA", "体育场": "#ABEBB6",
}


def get_tool_color(tool: str) -> Dict[str, str]:
    return TOOL_COLORS.get(tool, {"bg": "#95A5A6", "border": "#7F8C8D", "text": "#FFFFFF", "icon": "❓"})


def extract_subtype(tool_display: str) -> Optional[str]:
    subtypes = ["飞机", "车辆", "船只", "桥梁", "体育场"]
    for subtype in subtypes:
        if subtype in tool_display:
            return subtype
    return None


def adjust_brightness(hex_color: str, percent: int) -> str:
    hex_color = hex_color.lstrip('#')
    rgb = tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))
    new_rgb = tuple(max(0, min(255, c + percent)) for c in rgb)
    return f"#{new_rgb[0]:02x}{new_rgb[1]:02x}{new_rgb[2]:02x}"


def render_tool_card(tool: str, tool_display: str, index: int) -> str:
    color = get_tool_color(tool)
    subtype = extract_subtype(tool_display)

    if tool == "detect_closed_set" and subtype:
        color = {
            "bg": DETECT_SUBTYPE_COLORS.get(subtype, color["bg"]),
            "border": color["border"],
            "text": "#FFFFFF",
            "icon": color["icon"]
        }

    icon = color["icon"]
    display_name = tool_display.replace(f"-{subtype}", "") if subtype else tool_display

    return f"""
    <div style="display: flex; flex-direction: column; align-items: center; min-width: 120px;">
        <div style="
            background: linear-gradient(135deg, {color['bg']} 0%, {adjust_brightness(color['bg'], -20)} 100%);
            border: 3px solid {color['border']};
            border-radius: 12px;
            padding: 12px 16px;
            min-width: 110px;
            max-width: 150px;
            text-align: center;
            box-shadow: 0 4px 12px rgba(0,0,0,0.2);
            position: relative;
        ">
            <div style="
                position: absolute;
                top: -10px;
                left: 50%;
                transform: translateX(-50%);
                background: {color['border']};
                color: white;
                padding: 2px 8px;
                border-radius: 10px;
                font-size: 11px;
                font-weight: bold;
            ">#{index + 1}</div>
            <div style="font-size: 24px; margin-bottom: 4px;">{icon}</div>
            <div style="color: {color['text']}; font-size: 13px; font-weight: bold; line-height: 1.3;">{display_name}</div>
            {"<div style='font-size: 11px; color: #E8F5E9; margin-top: 4px;'>" + subtype + "</div>" if subtype else ""}
        </div>
    </div>
    """


def render_arrow() -> str:
    return """<div style="display: flex; align-items: center; justify-content: center; padding: 0 8px;">
        <div style="font-size: 28px; color: #3498DB; text-shadow: 0 2px 4px rgba(0,0,0,0.2);">→</div>
    </div>"""


def render_tool_chain(tools: List[str], llm_text: str = "") -> str:
    if not tools:
        return '<div style="color: #888; text-align: center; padding: 20px;">暂无工具调用</div>'

    tool_displays = display_tools(tools, llm_text)

    chain_html = """
    <div style="background: linear-gradient(180deg, #1E3A5F 0%, #0D2137 100%); border-radius: 16px; padding: 24px; margin: 16px 0; box-shadow: inset 0 2px 10px rgba(0,0,0,0.3);">
        <div style="display: flex; flex-wrap: wrap; align-items: center; justify-content: flex-start; gap: 4px;">
    """

    for i, (tool, display) in enumerate(zip(tools, tool_displays)):
        if i > 0:
            chain_html += render_arrow()
        chain_html += render_tool_card(tool, display, i)

    chain_html += "</div></div>"
    return chain_html


def render_thinking_process(text: str) -> str:
    if not text:
        return '<div style="color: #888; text-align: center; padding: 20px;">暂无思考过程</div>'

    escaped = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    for alias, real in TOOL_ALIAS_MAP.items():
        color = get_tool_color(real)
        display_name = TOOL_DISPLAY_NAMES.get(real, real)
        escaped = re.sub(
            rf'\b{re.escape(alias)}\b',
            f'<span style="background:{color["bg"]};color:{color["text"]};padding:2px 6px;border-radius:4px;font-weight:bold;">{display_name}</span>',
            escaped, flags=re.IGNORECASE
        )

    escaped = re.sub(r'(Step\s*\d+[:：])', r'<span style="color:#F39C12;font-weight:bold;">\1</span>', escaped)

    return f"""
    <div style="background: linear-gradient(180deg, #2C3E50 0%, #1A252F 100%); border-radius: 12px; padding: 20px; font-family: 'Courier New', monospace; font-size: 14px; line-height: 1.8; color: #ECF0F1; white-space: pre-wrap; word-break: break-word; max-height: 350px; overflow-y: auto; box-shadow: inset 0 2px 8px rgba(0,0,0,0.3);">{escaped}</div>
    """


def render_legend() -> str:
    legend_items = ""
    for tool, info in TOOL_COLORS.items():
        display_name = TOOL_DISPLAY_NAMES.get(tool, tool)
        legend_items += f"""
        <div style="display: flex; align-items: center; gap: 8px; padding: 4px 0;">
            <div style="width: 24px; height: 24px; background: {info['bg']}; border: 2px solid {info['border']}; border-radius: 6px; display: flex; align-items: center; justify-content: center; font-size: 12px;">{info['icon']}</div>
            <span style="color: #BDC3C7; font-size: 13px;">{display_name}</span>
        </div>
        """
    return f"""
    <div style="background: rgba(255,255,255,0.05); border-radius: 10px; padding: 12px 16px; margin-bottom: 16px;">
        <div style="color: #95A5A6; font-size: 12px; margin-bottom: 8px; text-transform: uppercase; letter-spacing: 1px;">图例</div>
        <div style="display: flex; flex-wrap: wrap; gap: 16px;">{legend_items}</div>
    </div>
    """


# ── Streamlit 页面配置 ────────────────────────────────────────

st.set_page_config(page_title="MiSKWA 智能路由系统", page_icon="🛰️", layout="wide", initial_sidebar_state="collapsed")

st.markdown("""
<style>
    .stApp { background: linear-gradient(135deg, #0F2027 0%, #203A43 50%, #2C5364 100%); }
    .main-title { font-size: 2.5rem; font-weight: bold; color: #FFFFFF; text-align: center; padding: 20px 0; text-shadow: 0 2px 10px rgba(0,0,0,0.3); }
    .subtitle { font-size: 1.1rem; color: #BDC3C7; text-align: center; margin-bottom: 30px; }
    .status-online { display: inline-flex; align-items: center; gap: 8px; color: #2ECC71; font-size: 14px; }
    .status-offline { display: inline-flex; align-items: center; gap: 8px; color: #E74C3C; font-size: 14px; }
    .custom-divider { height: 2px; background: linear-gradient(90deg, transparent, rgba(255,255,255,0.3), transparent); margin: 24px 0; }
    ::-webkit-scrollbar { width: 8px; height: 8px; }
    ::-webkit-scrollbar-track { background: rgba(255,255,255,0.1); border-radius: 4px; }
    ::-webkit-scrollbar-thumb { background: rgba(255,255,255,0.3); border-radius: 4px; }
    #MainMenu {visibility: hidden;} footer {visibility: hidden;} header {visibility: hidden;}
    .scenario-btn { background: linear-gradient(135deg, #3498DB 0%, #2980B9 100%); color: white; border: none; border-radius: 25px; padding: 12px 24px; font-size: 14px; cursor: pointer; transition: all 0.3s ease; box-shadow: 0 4px 15px rgba(52,152,219,0.3); width: 100%; margin: 4px 0; }
    .scenario-btn:hover { transform: translateY(-2px); box-shadow: 0 6px 20px rgba(52,152,219,0.4); }
    .scenario-btn-selected { background: linear-gradient(135deg, #27AE60 0%, #1E8449 100%); }
    .error-box { background: rgba(231,76,60,0.2); border: 2px dashed #E74C3C; border-radius: 12px; padding: 16px; margin: 12px 0; }
    .stage-header { color: #3498DB; font-size: 16px; font-weight: bold; margin: 16px 0 8px 0; padding-left: 8px; border-left: 3px solid #3498DB; }
</style>
""", unsafe_allow_html=True)


# ── 会话状态初始化 ───────────────────────────────────────────

if "result" not in st.session_state:
    st.session_state.result = None
if "pending_query" not in st.session_state:
    st.session_state.pending_query = None
if "query_type" not in st.session_state:
    st.session_state.query_type = None  # "scenario_0", "scenario_1", "scenario_2", "free_query"


# ── 预设问题（使用SCENARIOS中的原始指令） ─────────────────────────────────────

PRESET_SCENARIOS = [
    {
        "index": 0,
        "label": "🚀 ",
        "instruction": "找出基地的有威胁的目标，汇总简报。",
        "description": "找出基地的有威胁的目标，汇总简报"
    },
    {
        "index": 1,
        "label": "🚢 ",
        "instruction": "清点基地船只数量，并评估其活动情况。",
        "description": "清点基地船只数量，并评估其活动情况"
    },
    {
        "index": 2,
        "label": "📋 ",
        "instruction": "找出基地有威胁的目标，并生成简报。",
        "description": "找出基地有威胁的目标，并生成简报"
    },
]


def run_single_query(instruction: str, expected: List[str] = None):
    """执行单次查询，返回完整结果"""
    import time as time_module
    client = create_client()
    skill_knowledge = load_skill_knowledge()
    sys_prompt = build_system_prompt(skill_knowledge)

    result = {
        "instruction": instruction,
        "expected": expected,
        "stages": [],
        "final_tools": [],
        "llm_texts": [],
        "pass": False,
        "missing": {},
        "extra": {}
    }

    # 阶段1：初步规划
    stage1_start = time_module.time()
    plan1_text = call_llm(client, sys_prompt, instruction)
    plan1_tools = extract_tools(plan1_text)
    stage1_duration = time_module.time() - stage1_start

    result["stages"].append({
        "name": "阶段1：初步规划",
        "text": plan1_text,
        "tools": plan1_tools,
        "duration": stage1_duration
    })
    result["llm_texts"].append(plan1_text)

    # 根据模式决定后续阶段
    mode = None
    if expected:
        for s in SCENARIOS:
            if s["instruction"] == instruction:
                mode = s["mode"]
                break

    if mode == "rethink":
        # 场景2：检查是否需要反思
        needs_rethink = count_tools(plan1_text, "locate_feature") == 0

        if needs_rethink:
            stage2_start = time_module.time()
            rethink_prompt = build_rethink_prompt(skill_knowledge, instruction, plan1_text, plan1_tools)
            plan2_text = call_llm(client, rethink_prompt, f"用户指令：{instruction}\n请完成反思重规划。")
            plan2_tools = extract_tools(plan2_text)
            stage2_duration = time_module.time() - stage2_start

            result["stages"].append({
                "name": "阶段2：反思重规划",
                "text": plan2_text,
                "tools": plan2_tools,
                "duration": stage2_duration
            })
            result["llm_texts"].append(plan2_text)
            result["final_tools"] = plan2_tools
        else:
            result["stages"].append({
                "name": "阶段2：反思重规划",
                "text": "[无需重规划] 初步规划已包含所有必要能力",
                "tools": [],
                "duration": 0
            })
            result["final_tools"] = plan1_tools
    elif mode == "inject":
        # 场景3：注入错误后降级重规划
        error_msg = "OutOfMemoryError: 图像分割工具执行失败！某高级别通信系统启动，抢占8GB显存。轮廓提取不可用。"

        # 已执行步骤
        executed = []
        for t in plan1_tools:
            if t == "segment_by_point":
                break
            executed.append(t)

        result["stages"].append({
            "name": "阶段2：注入错误",
            "text": error_msg,
            "tools": [],
            "duration": 0,
            "is_error": True
        })

        stage3_start = time_module.time()
        replan_prompt = build_replan_prompt(skill_knowledge, instruction, executed, error_msg)
        plan3_text = call_llm(client, replan_prompt, f"请完成降级重规划。")
        plan3_tools = extract_tools(plan3_text)
        stage3_duration = time_module.time() - stage3_start

        result["stages"].append({
            "name": "阶段3：降级重规划",
            "text": plan3_text,
            "tools": plan3_tools,
            "duration": stage3_duration
        })
        result["llm_texts"].append(plan3_text)
        result["final_tools"] = executed + plan3_tools
    else:
        result["final_tools"] = plan1_tools

    # 验证
    if expected:
        verify_result = verify(expected, result["final_tools"])
        result["pass"] = verify_result["pass"]
        result["missing"] = verify_result["missing"]
        result["extra"] = verify_result["extra"]

    return result


def run_scenario_3_with_error():
    """运行场景3，先初步规划，再注入错误，再降级重规划"""
    import time as time_module
    client = create_client()
    skill_knowledge = load_skill_knowledge()
    sys_prompt = build_system_prompt(skill_knowledge)

    scenario = SCENARIOS[2]  # 场景3
    instruction = scenario["instruction"]
    expected = scenario["expected"]

    result = {
        "instruction": instruction,
        "expected": expected,
        "stages": [],
        "final_tools": [],
        "llm_texts": [],
        "pass": False,
        "missing": {},
        "extra": {}
    }

    # 阶段1：初步规划
    stage1_start = time_module.time()
    plan1_text = call_llm(client, sys_prompt, instruction)
    plan1_tools = extract_tools(plan1_text)
    stage1_duration = time_module.time() - stage1_start

    result["stages"].append({
        "name": "阶段1：初步规划",
        "text": plan1_text,
        "tools": plan1_tools,
        "duration": stage1_duration
    })
    result["llm_texts"].append(plan1_text)

    # 阶段2：注入错误
    error_msg = "OutOfMemoryError: 图像分割工具执行失败！某高级别通信系统启动，抢占8GB显存。轮廓提取不可用。"
    executed = []
    for t in plan1_tools:
        if t == "segment_by_point":
            break
        executed.append(t)

    result["stages"].append({
        "name": "阶段2：注入错误",
        "text": error_msg,
        "tools": [],
        "duration": 0,
        "is_error": True
    })

    # 阶段3：降级重规划
    stage3_start = time_module.time()
    replan_prompt = build_replan_prompt(skill_knowledge, instruction, executed, error_msg)
    plan3_text = call_llm(client, replan_prompt, f"请完成降级重规划。")
    plan3_tools = extract_tools(plan3_text)
    stage3_duration = time_module.time() - stage3_start

    result["stages"].append({
        "name": "阶段3：降级重规划",
        "text": plan3_text,
        "tools": plan3_tools,
        "duration": stage3_duration
    })
    result["llm_texts"].append(plan3_text)
    result["final_tools"] = executed + plan3_tools

    # 验证
    verify_result = verify(expected, result["final_tools"])
    result["pass"] = verify_result["pass"]
    result["missing"] = verify_result["missing"]
    result["extra"] = verify_result["extra"]

    return result


# ── 主界面 ───────────────────────────────────────────────────

st.markdown('<div class="main-title">🛰️ MiSKWA 智能路由系统</div>', unsafe_allow_html=True)
st.markdown('<div class="subtitle">遥感图像智能分析与工具调度平台</div>', unsafe_allow_html=True)

client = create_client()
server_online = check_server(client)

col1, col2 = st.columns([1, 2])
with col1:
    if server_online:
        st.markdown('<div class="status-online">● 服务在线</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="status-offline">● 服务离线</div>', unsafe_allow_html=True)
        st.error("❌ 大模型服务未启动")
        st.stop()

st.markdown('<div class="custom-divider"></div>', unsafe_allow_html=True)

# 处理待执行的查询
if st.session_state.pending_query:
    query = st.session_state.pending_query
    query_type = st.session_state.query_type
    st.session_state.pending_query = None
    st.session_state.query_type = None

    with st.spinner("🤔 模型正在思考，请稍候..."):
        if query_type == "scenario_2_with_error":
            st.session_state.result = run_scenario_3_with_error()
        else:
            expected = None
            if query_type and query_type.startswith("scenario_"):
                idx = int(query_type.split("_")[1])
                if idx < len(SCENARIOS):
                    expected = SCENARIOS[idx]["expected"]
            st.session_state.result = run_single_query(query, expected)

# 主布局
col_left, col_right = st.columns([1, 1.5])

# ── 左侧：场景选择与自由输入 ──
with col_left:
    st.markdown("### 快速输入")

    # 预设场景按钮
    for scenario_info in PRESET_SCENARIOS:
        idx = scenario_info["index"]
        instruction = scenario_info["instruction"]

        if idx == 2:
            # 场景3需要特殊处理（注入错误）
            col_a, col_b = st.columns(2)
            with col_a:
                if st.button(f"▶️ {scenario_info['label']}\n{scenario_info['description']}", key=f"scenario_{idx}", use_container_width=True):
                    st.session_state.pending_query = instruction
                    st.session_state.query_type = f"scenario_{idx}"
                    st.rerun()
            with col_b:
                if st.button("💥+错误注入", key=f"inject_{idx}", use_container_width=True, type="primary"):
                    st.session_state.pending_query = instruction
                    st.session_state.query_type = "scenario_2_with_error"
                    st.rerun()
        else:
            if st.button(f"▶️ {scenario_info['label']}\n{scenario_info['description']}", key=f"scenario_{idx}", use_container_width=True):
                st.session_state.pending_query = instruction
                st.session_state.query_type = f"scenario_{idx}"
                st.rerun()

    # 自由输入
    st.markdown("---")
    st.markdown("### 💬 自由提问")
    with st.form(key="free_query_form", clear_on_submit=True):
        free_query = st.text_area(
            "输入您的问题",
            placeholder="例如：分析这张遥感图像中的所有建筑...",
            height=80,
            label_visibility="collapsed"
        )
        if st.form_submit_button("🚀 提交", use_container_width=True):
            if free_query.strip():
                st.session_state.pending_query = free_query.strip()
                st.session_state.query_type = "free_query"
                st.rerun()

    # 清除按钮
    st.markdown("---")
    if st.button("🗑️ 清除结果", use_container_width=True):
        st.session_state.result = None
        st.rerun()

# ── 右侧：执行结果展示 ──
with col_right:
    if st.session_state.result:
        result = st.session_state.result

        st.markdown(f"### 📊 执行结果")
        st.markdown(f"**指令:** {result['instruction']}")

        # 显示每个阶段
        for stage in result["stages"]:
            st.markdown(f"<div class='stage-header'>{stage['name']}</div>", unsafe_allow_html=True)

            if stage.get("is_error"):
                st.markdown(f"""
                <div class='error-box'>
                    <div style="color: #E74C3C; font-weight: bold;">⚠️ OutOfMemoryError</div>
                    <div style="color: #BDC3C7; font-size: 13px;">图像分割工具执行失败！某高级别通信系统启动，抢占8GB显存。轮廓提取不可用。</div>
                </div>
                """, unsafe_allow_html=True)
                st.markdown(f"⏱️ 耗时: {stage['duration']:.2f}秒")
            else:
                st.markdown(render_thinking_process(stage["text"]), unsafe_allow_html=True)
                st.markdown(f"⏱️ 耗时: {stage['duration']:.2f}秒")

                if stage["tools"]:
                    tool_display = display_tools(stage["tools"], stage["text"])
                    st.markdown(f"**工具:** {' → '.join(tool_display)}")

        # 验证结果
        if result["expected"]:
            st.markdown("---")
            st.markdown("### ✅ 验证结果")

            expected_display = display_tools(result["expected"], "")
            actual_display = display_tools(result["final_tools"], "\n".join(result["llm_texts"]))

            if result["pass"]:
                st.success("✓ 验证通过！")
            else:
                st.error("✗ 验证未通过")

            col_exp, col_act = st.columns(2)
            with col_exp:
                st.markdown("**预期 (真值)**")
                for tool in expected_display:
                    st.code(tool, language=None)
            with col_act:
                st.markdown("**实际结果**")
                for tool in actual_display:
                    st.code(tool, language=None)

            if result["missing"]:
                st.warning(f"缺失: {result['missing']}")
            if result["extra"]:
                st.warning(f"多余: {result['extra']}")

    else:
        st.info("👈 请选择一个场景或输入问题开始执行")

# ── 详细信息 ──
with st.expander("📜 完整规划内容", expanded=False):
    if st.session_state.result:
        for i, stage in enumerate(st.session_state.result["stages"]):
            if not stage.get("is_error"):
                st.markdown(f"**{stage['name']}**")
                st.text_area(f"输出_{i}", stage["text"], height=150, disabled=True, label_visibility="collapsed")
