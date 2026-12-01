"""로컬 완료 점검(Phase 5): LLM 고지 누락, 비밀값 노출, 환경변수 설명, Dockerfile, 테스트 기준선."""

import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def tracked() -> list[Path]:
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
    return [ROOT / f for f in out if f]


def test_llm_call_sites_show_notice():
    """LLM을 부르는 화면 파일은 실행 버튼 옆 고지(app/llm_notice.py)를 쓴다."""
    missing = [p.name for p in (ROOT / "app").glob("*.py")
               if "get_provider(" in (t := p.read_text(encoding="utf-8")) and "llm_notice." not in t]
    assert missing == []


def test_no_secrets_tracked():
    files = tracked()
    assert not any(f.name == ".env" for f in files)
    env = ROOT / ".env"
    if not env.exists():
        pytest.skip(".env 없음")
    from dotenv import dotenv_values

    secret = re.compile(r"KEY|SECRET|PASSWORD|TOKEN")  # 모델 이름 같은 공개 값은 문서에 나와도 된다
    values = {v for k, v in dotenv_values(env).items() if secret.search(k) and v and len(v) >= 8}
    leaked = []
    for f in files:
        if not f.is_file() or f.stat().st_size > 5_000_000:
            continue
        try:
            text = f.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        if any(v in text for v in values):
            leaked.append(str(f.relative_to(ROOT)))  # 값은 보여 주지 않는다
    assert leaked == []


SYSTEM = {"PATH", "HOME", "TZ", "PYTHONPATH", "STREAMLIT_SERVER_PORT"}
ENV_READ = re.compile(r"""(?:os\.environ\.get|os\.getenv|os\.environ\[|_limit|environ\.get)\(?\s*["']([A-Z][A-Z0-9_]{2,})["']""")


def test_env_example_lists_all_env_reads():
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    named = set(re.findall(r"^#?\s*([A-Z][A-Z0-9_]+)=", example, flags=re.M))
    used = set()
    for d in ("app", "core"):
        for p in (ROOT / d).rglob("*.py"):
            used |= set(ENV_READ.findall(p.read_text(encoding="utf-8")))
    assert sorted(used - named - SYSTEM) == []


def test_dockerfile_has_office_fonts_and_volume():
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    for need in ("libreoffice-writer", "fonts-nanum", "VOLUME /data", "EXPOSE 8501"):
        assert need in text, need


def test_baseline_test_count():
    """지시서의 기존 335개 테스트 기준선 이상(e2e·live 포함 전체 수집)."""
    out = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-m", "", "-p", "no:cacheprovider"],
                         cwd=ROOT, capture_output=True, text=True).stdout
    n = int(re.search(r"(\d+) tests? collected", out).group(1))
    assert n >= 335, n
