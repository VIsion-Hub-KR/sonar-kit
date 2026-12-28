import os
import subprocess
import sys

import pytest

from conftest import APP_ROOT


def test_spec_exists_and_names():
    spec = (APP_ROOT / "packaging" / "LectureHelper.spec").read_text(encoding="utf-8")
    assert "name='LectureHelper'" in spec or 'name="LectureHelper"' in spec
    assert "lecturehelper" in spec and "CFBundleURLTypes" in spec
    assert "icon" in spec and (APP_ROOT / "packaging" / "launch.py").exists()
    assert "faster_whisper" in spec and "transcribe_cpp_native" in spec and "prompts" in spec


def test_launchers_exist():
    command = (APP_ROOT / "실행.command").read_text(encoding="utf-8")
    bat = (APP_ROOT / "실행.bat").read_text(encoding="utf-8")
    assert "python -m lecture_helper" in command and "python -m lecture_helper" in bat


def test_icons_exist():
    assert (APP_ROOT / "packaging" / "icon.png").exists()
    from scripts.build_app import make_icons
    icns, ico = make_icons(APP_ROOT / "packaging")
    assert ico.exists() and ico.stat().st_size > 1000
    if sys.platform == "darwin":
        assert icns.exists()


def test_build_dir_avoids_glob_characters(tmp_path):
    from scripts.build_app import needs_clean_copy
    assert needs_clean_copy(tmp_path / "[Workspace]" / "app") is True
    assert needs_clean_copy(tmp_path / "plain" / "app") is False


@pytest.mark.real
def test_built_app_self_test():
    env = dict(os.environ, PYTHONIOENCODING="utf-8")  # 한국어 Windows(cp949)에서도 UTF-8로 주고받는다
    done = subprocess.run([sys.executable, str(APP_ROOT / "scripts" / "build_app.py")], cwd=APP_ROOT,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800, env=env)
    assert done.returncode == 0, done.stdout[-2000:] + done.stderr[-2000:]
    assert "SELF_TEST_OK" in done.stdout


def test_smoke_ui_flag(tmp_path):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", LECTURE_HELPER_HOME=str(tmp_path), PYTHONIOENCODING="utf-8")
    done = subprocess.run([sys.executable, "-m", "lecture_helper", "--smoke-ui"], cwd=APP_ROOT, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=120, env=env)
    assert done.returncode == 0, done.stderr[-1500:]
    assert done.stdout.strip().splitlines()[-1] == "UI_SMOKE_OK"
