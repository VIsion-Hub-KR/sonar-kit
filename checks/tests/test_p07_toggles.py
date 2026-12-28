import json

import numpy as np
from PySide6.QtCore import QEvent, QPointF
from PySide6.QtGui import QEnterEvent
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QWidget

from fakes.fake_asr import FakeTranscriber
from fakes.fake_audio import FakeSource
from helpers import make_services


class CountingCapturer:
    def __init__(self):
        self.running = False
        self.starts = 0

    def start(self):
        self.running, self.starts = True, self.starts + 1

    def stop(self):
        self.running = False


def recording_window(qtbot, capturer=None):
    from lecture_helper.ui.main_window import MainWindow
    mic = FakeSource("mic", 0.2 * np.ones(16000 * 5, np.float32))
    system = FakeSource("system", 0.3 * np.ones(16000 * 5, np.float32))
    capturer = capturer or CountingCapturer()
    services = make_services(make_sources=lambda s: [mic, system], make_engine=lambda s: FakeTranscriber(),
                             make_frame_capturer=lambda *a, **k: capturer,
                             make_echo_canceller=lambda s: None,
                             grab_preview=lambda monitor: np.full((90, 160, 3), 120, np.uint8))
    from lecture_helper.session import LectureController
    controller = LectureController(services, threaded=False)
    window = MainWindow(services, controller)
    qtbot.addWidget(window)
    return window, controller, mic, system, capturer


def push(controller, mic, system, seconds):
    for _ in range(int(seconds / 0.05)):
        mic.push(0.05)
        system.push(0.05)
    controller.process_pending()


def test_toggles_do_not_restart(qtbot):
    window, controller, mic, system, capturer = recording_window(qtbot)
    controller.new_record()
    controller.start()
    record = controller.record
    push(controller, mic, system, 0.5)
    for name in ["screenToggle", "systemAudioToggle", "micToggle"]:
        window.findChild(QPushButton, name).click()
    push(controller, mic, system, 0.5)
    controller.stop()
    assert controller.record is record
    assert [p.name for p in (record.folder / "recordings").glob("*.wav")] == ["recording-001.wav"]
    lines = [json.loads(l) for l in (record.folder / "capture-input-journal.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [(l["kind"], l["on"]) for l in lines] == [("screen", False), ("system", False), ("mic", False)]


def test_screen_off_stops_frames(qtbot):
    window, controller, mic, system, capturer = recording_window(qtbot)
    controller.new_record()
    controller.start()
    assert capturer.running
    window.findChild(QPushButton, "screenToggle").click()
    assert not capturer.running
    window.findChild(QPushButton, "screenToggle").click()
    assert capturer.running and capturer.starts == 2


def test_system_audio_off_excluded(qtbot):
    window, controller, mic, system, capturer = recording_window(qtbot)
    references = []

    class Spy:
        def process(self, m, ref):
            references.append(float(ref.mean()))
            return m

    controller.services.make_echo_canceller = lambda s: Spy()
    levels = []
    controller.level.connect(levels.append)
    controller.new_record()
    controller.start()
    window.findChild(QPushButton, "systemAudioToggle").click()
    push(controller, mic, system, 0.5)
    assert abs(levels[-1] - 0.2) < 1e-3          # 마이크만 섞인다
    assert references and abs(references[-1] - 0.3) < 1e-3  # 참조 신호는 계속 받는다


def test_toggle_choice_remembered(qtbot):
    window, controller, *_ = recording_window(qtbot)
    window.findChild(QPushButton, "screenToggle").click()
    assert window.services.settings.ui["screen_on"] is False
    from lecture_helper.settings import Settings
    assert Settings.load().ui["screen_on"] is False


def test_hover_preview_shows_monitor(qtbot, tmp_path):
    window, controller, *_ = recording_window(qtbot)
    window.show()
    button = window.findChild(QPushButton, "screenToggle")
    QApplication.sendEvent(button, QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5)))
    preview = window.findChild(QWidget, "screenPreview")
    assert preview is not None and preview.isVisible()
    assert not preview.image_label.pixmap().isNull()
    assert "내장 디스플레이" in preview.info_label.text() and "1512×982" in preview.info_label.text()
    QApplication.sendEvent(button, QEvent(QEvent.Leave))
    assert not preview.isVisible() and preview.image_label.pixmap().isNull()


class UnavailableSource(FakeSource):
    """권한이 없어 열리지 않는 컴퓨터 소리."""

    def start(self, callback, on_error=None):
        from lecture_helper.audio.sources import DeviceLostError
        raise DeviceLostError("컴퓨터 소리를 받을 수 없습니다. 화면 기록 권한을 확인해 주세요.")


def test_system_audio_failure_stays_visible(qtbot):
    from lecture_helper.session import LectureController
    from lecture_helper.ui.main_window import MainWindow
    mic = FakeSource("mic", 0.2 * np.ones(16000 * 5, np.float32))
    services = make_services(make_sources=lambda s: [mic, UnavailableSource("system")],
                             make_engine=lambda s: FakeTranscriber(), make_echo_canceller=lambda s: None)
    controller = LectureController(services, threaded=False)
    window = MainWindow(services, controller)
    qtbot.addWidget(window)
    controller.new_record()
    controller.start()
    assert controller.state == "recording"  # 마이크만으로 계속 녹음한다
    status = window.findChild(QLabel, "captureStatusLabel").text()
    assert "녹음 중" in status and "컴퓨터 소리를 받을 수 없습니다" in status  # 경고가 '녹음 중'에 덮이지 않는다
    controller.stop()


class BrokenSource(FakeSource):
    """예상 못 한 오류(DeviceLostError가 아님)로 열리지 않는 컴퓨터 소리."""

    def start(self, callback, on_error=None):
        raise RuntimeError("Output is overriding existing Objective-C class")


def test_unexpected_system_audio_error_keeps_mic_recording(qtbot):
    from lecture_helper.session import LectureController
    from lecture_helper.ui.main_window import MainWindow
    mic = FakeSource("mic", 0.2 * np.ones(16000 * 5, np.float32))
    services = make_services(make_sources=lambda s: [mic, BrokenSource("system")],
                             make_engine=lambda s: FakeTranscriber(), make_echo_canceller=lambda s: None)
    controller = LectureController(services, threaded=False)
    window = MainWindow(services, controller)
    qtbot.addWidget(window)
    controller.new_record()
    controller.start()  # 오류가 시작 버튼 밖으로 새어 나가 아무 반응 없이 끝나지 않는다
    assert controller.state == "recording" and [s.name for s in controller.sources] == ["mic"]
    status = window.findChild(QLabel, "captureStatusLabel").text()
    assert "녹음 중" in status and "컴퓨터 소리를 열 수 없습니다" in status
    controller.stop()
