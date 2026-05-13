#!/bin/bash
# MiSKWA Streamlit 启动脚本

echo "======================================"
echo "  🛰️ MiSKWA 智能路由系统"
echo "======================================"
echo ""

# 检查 streamlit 是否安装
if ! python -c "import streamlit" 2>/dev/null; then
    echo "正在安装 Streamlit..."
    pip install streamlit -q
fi

# 启动 Streamlit
echo "正在启动前端服务..."
echo ""
streamlit run streamlit_app.py --server.headless true --server.port 8501
