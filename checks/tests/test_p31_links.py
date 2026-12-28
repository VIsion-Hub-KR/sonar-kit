import subprocess
import sys
import uuid

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QLabel, QPushButton

from conftest import APP_ROOT
from helpers import make_services
from lecture_helper.features import record_links as rl
from lecture_helper.store import RecordStore


def test_link_format_and_parse():
    link = rl.link_for("abc123")
    assert link == "lecturehelper://record/abc123"
    assert rl.parse_url(link) == "abc123" and rl.parse_url("https://example.com") is None
    assert rl.parse_url("lecturehelper://record/") is None


def test_second_instance_forwards_url(qtbot):
    name = f"lh-test-{uuid.uuid4().hex[:8]}"
    server = rl.LinkServer(name)
    assert server.listen()
    got = []
    server.received.connect(got.append)
    # 두 번째 앱은 다른 프로세스다. Windows 파이프는 같은 프로세스에서 바로 끊으면 데이터를 버린다.
    code = (f"import sys; sys.path.insert(0, {str(APP_ROOT)!r}); "
            "from lecture_helper.features import record_links as rl; "
            f"sys.exit(0 if rl.send_to_running({name!r}, 'lecturehelper://record/xyz', 2000) else 1)")
    second = subprocess.Popen([sys.executable, "-c", code])
    qtbot.waitUntil(lambda: second.poll() is not None, timeout=15000)
    assert second.returncode == 0
    qtbot.waitUntil(lambda: got == ["lecturehelper://record/xyz"], timeout=3000)
    server.close()
    assert rl.send_to_running(name, "lecturehelper://record/xyz", timeout_ms=300) is False


def window(qtbot):
    from lecture_helper.ui.main_window import MainWindow
    w = MainWindow(make_services())
    qtbot.addWidget(w)
    return w


def test_copy_toast(qtbot):
    w = window(qtbot)
    record = w.controller.new_record()
    w.findChild(QPushButton, "copyLinkButton").click()
    assert QGuiApplication.clipboard().text() == f"lecturehelper://record/{record.id}"
    toast = w.findChild(QLabel, "toastLabel")
    assert not toast.isHidden() and toast.text() == "복사되었습니다"


def test_handle_url_opens_record(qtbot):
    target = RecordStore().create()
    w = window(qtbot)
    w.controller.new_record()
    w.handle_url(rl.link_for(target.id))
    assert w.controller.record.id == target.id
