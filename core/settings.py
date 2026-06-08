from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
ASSET_ROOT = REPO_ROOT / "model_a_img"
TEST_IMAGES_ROOT = ASSET_ROOT / "test_imgs"
YOLO_MODEL_PATH = ASSET_ROOT / "yolo26m" / "best.pt"
SAM3_MODEL_PATH = ASSET_ROOT / "y_sam3" / "sam3.pt"

DEFAULT_QUESTION = "侦察西南角港口附近船只动向"
DEFAULT_IMAGE_BY_QUESTION = {
    "侦察西南角港口附近船只动向": str(TEST_IMAGES_ROOT / "0010.jpg"),
    "汇报该区域情况": str(TEST_IMAGES_ROOT / "zs_2_imgs" / "04283.jpg"),
}
FIXED_SCENE_QUESTIONS = set(DEFAULT_IMAGE_BY_QUESTION)
SKILLS_DIR = "skills"
SCENE_SKILL_PATH = str(REPO_ROOT / "skills" / "scene" / "scene.md")
ROUTER_API_URL = "http://127.0.0.1:8000/v1/chat/completions"
ROUTER_MODEL = "qwen"
