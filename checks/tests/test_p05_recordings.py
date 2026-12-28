import json

import numpy as np
import soundfile as sf

from conftest import FIXTURES
from fakes.fake_asr import FakeTranscriber
from fakes.fake_audio import FakeSource, wav
from helpers import make_services
from lecture_helper.audio.recorder import Recorder
from lecture_helper.screen.capture import FrameCapturer
from lecture_helper.screen.monitors import Monitor


def duration(path):
    info = sf.info(str(path))
    return info.frames / info.samplerate


def test_pause_resume_new_file(tmp_path):
    recorder = Recorder(tmp_path)
    first = recorder.begin()
    recorder.write(np.zeros(16000, np.float32))
    recorder.end()
    second = recorder.begin()
    recorder.write(np.zeros(8000, np.float32))
    recorder.end()
    assert first.name == "recording-001.wav" and second.name == "recording-002.wav"
    assert abs(duration(first) - 1.0) < 0.01 and abs(duration(second) - 0.5) < 0.01


def test_never_overwrite(tmp_path):
    (tmp_path / "recordings").mkdir()
    for n in (1, 3):
        sf.write(str(tmp_path / "recordings" / f"recording-00{n}.wav"), np.zeros(10, np.float32), 16000)
    path = Recorder(tmp_path).begin()
    assert path.name == "recording-004.wav"


def test_silence_kept(tmp_path):
    recorder = Recorder(tmp_path)
    path = recorder.begin()
    for _ in range(200):
        recorder.write(np.zeros(800, np.float32))
    recorder.end()
    assert abs(duration(path) - 10.0) < 0.05
    info = sf.info(str(path))
    assert info.samplerate == 16000 and info.channels == 1 and info.subtype == "PCM_16"


def test_unicode_path(tmp_path):
    folder = tmp_path / "한글 폴더 이름" / "기록 1"
    recorder = Recorder(folder)
    path = recorder.begin()
    recorder.write(0.1 * np.ones(1600, np.float32))
    recorder.end()
    data, rate = sf.read(str(path), dtype="float32")
    assert rate == 16000 and data.size == 1600


def test_controller_writes_recordings(qtbot):
    from lecture_helper.session import LectureController
    mic = FakeSource("mic", wav(FIXTURES / "korean-10s.wav"))
    services = make_services(make_sources=lambda s: [mic], make_engine=lambda s: FakeTranscriber(),
                             make_frame_capturer=lambda *a, **k: None)
    controller = LectureController(services, threaded=False)
    controller.new_record()
    controller.start()
    mic.push(3.0)
    controller.process_pending()
    controller.pause()
    controller.start()
    mic.push(1.0)
    controller.process_pending()
    controller.stop()
    files = sorted((controller.record.folder / "recordings").glob("recording-*.wav"))
    assert [f.name for f in files] == ["recording-001.wav", "recording-002.wav"]
    assert abs(duration(files[0]) - 3.0) < 0.06 and abs(duration(files[1]) - 1.0) < 0.06


def monitor():
    return Monitor(id="m2", name="외장 모니터", x=0, y=0, width=640, height=360, scale=1.0, primary=False)


def test_frames_saved_only_on_change(tmp_path):
    images = [np.full((360, 640, 3), 30, np.uint8), np.full((360, 640, 3), 30, np.uint8),
              np.full((360, 640, 3), 200, np.uint8)]
    seen = []

    def grab(m):
        seen.append(m.id)
        return images.pop(0)

    times = iter([5.0, 10.0, 15.0])
    capturer = FrameCapturer(tmp_path, monitor(), now=lambda: next(times), grab=grab)
    for _ in range(3):
        capturer.capture_once()
    files = sorted((tmp_path / "frames").glob("frame-*.jpg"))
    assert [f.name for f in files] == ["frame-00001.jpg", "frame-00002.jpg"]
    journal = [json.loads(line) for line in (tmp_path / "screen-journal.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [j["t"] for j in journal] == [5.0, 15.0] and seen == ["m2"] * 3
    assert all(j["monitor"] == "m2" for j in journal)


def test_frame_interval_is_five_seconds():
    from lecture_helper.screen.capture import FRAME_INTERVAL
    assert FRAME_INTERVAL == 5.0


def test_main_window_excludes_itself_from_capture(qtbot, monkeypatch):
    calls = []
    monkeypatch.setattr("lecture_helper.screen.exclude.exclude_from_capture", lambda widget: calls.append(widget))
    from lecture_helper.ui.main_window import MainWindow
    window = MainWindow(make_services())
    qtbot.addWidget(window)
    window.show()
    qtbot.waitUntil(lambda: bool(calls), timeout=2000)
    assert calls[0] is window


def test_capture_loop_waits_one_interval(tmp_path):
    """반복 찍기는 한 번에 한 간격만 기다린다(5초 간격이 10초가 되지 않게)."""
    import time
    stamps = []

    def grab(_monitor):
        stamps.append(time.monotonic())
        return np.full((36, 64, 3), len(stamps) * 40 % 255, np.uint8)  # 매번 다른 화면

    capturer = FrameCapturer(tmp_path, monitor(), now=lambda: 0.0, grab=grab, interval=0.1)
    capturer.start()
    time.sleep(0.75)
    capturer.stop()
    gaps = [b - a for a, b in zip(stamps, stamps[1:])]
    assert len(gaps) >= 4
    assert sorted(gaps)[len(gaps) // 2] < 0.15


def test_monitor_unplug_pauses_with_message(qtbot):
    from lecture_helper.screen.capture import MONITOR_LOST_MESSAGE, MonitorLostError
    from lecture_helper.session import LectureController
    calls = []

    def grab(monitor):
        calls.append(monitor.id)
        if len(calls) > 1:
            raise MonitorLostError(MONITOR_LOST_MESSAGE)
        return np.full((36, 64, 3), 100, np.uint8)

    mic = FakeSource("mic", np.zeros(16000 * 5, np.float32))
    services = make_services(make_sources=lambda s: [mic], make_engine=lambda s: FakeTranscriber(),
                             make_echo_canceller=lambda s: None,
                             make_frame_capturer=lambda folder, monitor, now: FrameCapturer(folder, monitor, now, grab=grab,
                                                                                            interval=0.01))
    controller = LectureController(services, threaded=False)
    errors = []
    controller.error.connect(errors.append)
    controller.new_record()
    controller.start()

    def paused():
        controller.process_pending()
        return controller.state == "paused"

    qtbot.waitUntil(paused, timeout=3000)
    assert errors[-1] == MONITOR_LOST_MESSAGE and "모니터가 연결 해제되어 일시정지했습니다" in errors[-1]
    qtbot.wait(50)
    assert len(calls) == 2  # 모니터가 사라진 뒤에는 더 찍지 않는다


def test_unplugged_monitor_is_not_replaced_by_another(monkeypatch, tmp_path, qtbot):
    import mss
    import pytest
    from lecture_helper.screen import capture
    left = {"left": 0, "top": 0, "width": 800, "height": 800}
    right = {"left": 800, "top": 0, "width": 800, "height": 800}
    grabbed = []

    class FakeShot:
        monitors = [{"left": 0, "top": 0, "width": 1600, "height": 800}, left, right]

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def grab(self, region):
            grabbed.append(dict(region))
            return np.full((36, 64, 4), 80 + 40 * len(grabbed), np.uint8)

    monkeypatch.setattr(mss, "MSS", FakeShot)
    monitor = Monitor("m1", "모니터 1", 0, 0, 800, 800, 1.0, True)  # 오프스크린 Qt 화면은 (0, 0)
    capturer = capture.FrameCapturer(tmp_path, monitor, lambda: 0.0)
    assert capturer.capture_once() is not None
    FakeShot.monitors = [FakeShot.monitors[0], right]  # 보던 모니터를 뺐다
    with pytest.raises(capture.MonitorLostError):
        capturer.capture_once()
    assert [g["left"] for g in grabbed] == [0]  # 남은 다른 모니터를 대신 찍어 AI에 보내지 않는다


def test_capture_thread_does_not_call_qt(monkeypatch, tmp_path, qtbot):
    import threading
    from lecture_helper.screen import capture
    seen = []

    def region(monitor):
        seen.append(("region", threading.current_thread().name))
        return {"left": 0, "top": 0, "width": 64, "height": 36}

    def grab_region(found):
        seen.append(("grab", threading.current_thread().name))
        return np.full((36, 64, 3), 50, np.uint8)

    monkeypatch.setattr(capture, "physical_region", region)
    monkeypatch.setattr(capture, "grab_region", grab_region)
    capturer = capture.FrameCapturer(tmp_path, Monitor("m1", "모니터 1", 0, 0, 64, 36, 1.0, True), lambda: 0.0,
                                     interval=0.01)
    assert seen == [("region", threading.main_thread().name)]  # Qt로 영역을 찾는 일은 화면 스레드에서
    capturer.start()
    qtbot.waitUntil(lambda: len(seen) >= 3, timeout=3000)
    capturer.stop()
    assert {name for kind, name in seen if kind == "grab"} == {"frame-capture"}
