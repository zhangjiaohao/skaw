#!/usr/bin/env bash
set -euo pipefail
cd /root/autodl-tmp/code/agent/skaw
conda run -n u streamlit run streamlit_app.py --server.address 0.0.0.0 --server.port 8501
