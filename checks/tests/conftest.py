import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    # Windows의 화면 없는 Qt는 글꼴을 못 찾아 굵게를 마크다운에 쓰지 못한다(실제 화면에서는 됨)
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
# 키트에서는 테스트가 checks/tests에 있으므로 run_check.py가 앱 폴더를 알려 준다
APP_ROOT = Path(os.environ.get("LECTURE_HELPER_APP_ROOT") or Path(__file__).resolve().parents[1])
FIXTURES = Path(__file__).resolve().parent / "fixtures"
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))


def pytest_addoption(parser):
    parser.addoption("--run-real", action="store_true", default=False, help="run tests marked real")


def pytest_collection_modifyitems(config, items):
    if config.getoption("--run-real"):
        return
    skip = pytest.mark.skip(reason="needs --run-real")
    for item in items:
        if "real" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(autouse=True)
def app_home(tmp_path, monkeypatch):
    """Every test gets its own app data folder."""
    home = tmp_path / "app-home"
    monkeypatch.setenv("LECTURE_HELPER_HOME", str(home))
    return home


@pytest.fixture
def real_models_dir():
    """Real Whisper models downloaded by P0 (or the developer cache)."""
    path = os.environ.get("LECTURE_HELPER_REAL_MODELS")
    if path:
        return Path(path)
    from lecture_helper import paths
    return paths.default_app_data_dir() / "models"


@pytest.fixture(autouse=True)
def clear_clipboard_after_test():
    """오프스크린 Qt는 서식 있는 클립보드를 남긴 채 끝나면 종료 시 충돌한다(실제 화면에서는 없음)."""
    yield
    from PySide6.QtGui import QGuiApplication
    if QGuiApplication.instance() is not None:
        QGuiApplication.clipboard().clear()
