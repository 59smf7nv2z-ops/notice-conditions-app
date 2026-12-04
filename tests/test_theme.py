"""작업 화면 테마: 셸과 같은 토큰(파랑·회색 바탕·한글 글꼴)을 config 테마·전역 스타일·지도 색이 함께 쓴다."""

import re
import tomllib
from pathlib import Path

from app import entry_shell, map_style, motion

ROOT = Path(__file__).resolve().parents[1]
TOKENS = (ROOT / "app/components/tokens.css").read_text(encoding="utf-8")


def token(name: str) -> str:
    return re.search(rf"--{name}:\s*([^;]+);", TOKENS).group(1).strip()


def test_config_theme_uses_shell_tokens():
    theme = tomllib.loads((ROOT / ".streamlit/config.toml").read_text(encoding="utf-8"))["theme"]
    assert theme["primaryColor"] == token("accent") == "#1d56bc"
    assert theme["backgroundColor"] == token("bg") and theme["textColor"] == token("ink")
    assert "Apple SD Gothic Neo" in theme["font"]


def test_global_style_and_shell_share_one_token_file():
    assert TOKENS in motion.css() and TOKENS in entry_shell.CSS
    assert "cubic-bezier(0.22, 1, 0.36, 1)" in TOKENS


def test_no_old_red_left_in_app():
    files = [p for p in (ROOT / "app").rglob("*") if p.suffix in {".py", ".css", ".js", ".html"}]
    assert [p.name for p in files if "c8323a" in p.read_text(encoding="utf-8").lower()] == []


def test_status_colors_match_tokens_and_differ_from_action_blue():
    assert map_style.COLORS["CANDIDATE"] == token("st-ok")
    assert map_style.COLORS["NEEDS_CHECK"] == token("st-check")
    assert map_style.COLORS["ORDINANCE_ONLY"] == token("st-ord") != token("accent")
