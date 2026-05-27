from __future__ import annotations

DEFAULT_QUESTION = "侦察西南角港口附近船只动向"
DEFAULT_IMAGE_BY_QUESTION = {
    "侦察西南角港口附近船只动向": "/root/autodl-tmp/code/agent/test_imgs/0010.jpg",
    "汇报该区域情况": "/root/autodl-tmp/code/agent/test_imgs/zs_2_imgs/11979.jpg",
}
FIXED_SCENE_QUESTIONS = set(DEFAULT_IMAGE_BY_QUESTION)
SKILLS_DIR = "skills"
SCENE_SKILL_PATH = "skills/scene/scene.md"
ROUTER_API_URL = "http://127.0.0.1:8000/v1/chat/completions"
ROUTER_MODEL = "qwen"
