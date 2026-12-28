import json
import sys
import time

import numpy as np
from PySide6.QtCore import QCoreApplication, QElapsedTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QPushButton, QWidget

from conftest import FIXTURES
from fakes.fake_asr import FakeTranscriber
from fakes.fake_audio import FakeSource, wav
from helpers import make_services
from lecture_helper.asr.live import LiveTranscriber
from lecture_helper.audio.vad import StreamingVAD
from lecture_helper.store import Paragraph, RecordStore


def feed(live, pcm, step=800):
    for i in range(0, len(pcm), step):
        chunk = pcm[i:i + step]
        if chunk.size < step:
            chunk = np.pad(chunk, (0, step - chunk.size))
        live.feed(chunk)
    live.flush()


def test_silence_makes_no_paragraph():
    finals, engine = [], FakeTranscriber()
    live = LiveTranscriber(engine, StreamingVAD(), on_partial=lambda t: None, on_final=finals.append)
    rng = np.random.default_rng(1)
    pcm = np.concatenate([np.zeros(16000 * 15, np.float32),
                          (0.01 * rng.standard_normal(16000 * 15)).astype(np.float32)])
    feed(live, pcm)
    assert finals == []
    assert engine.calls == 0


def test_speech_makes_final_paragraph():
    finals, partials = [], []
    live = LiveTranscriber(FakeTranscriber(), StreamingVAD(), on_partial=partials.append, on_final=finals.append)
    speech = wav(FIXTURES / "korean-10s.wav")
    feed(live, np.concatenate([np.zeros(16000, np.float32), speech, np.zeros(32000, np.float32)]))
    assert len(finals) >= 1
    assert partials, "말하는 동안 부분 전사가 나와야 한다"
    assert 0.5 <= finals[0].start <= 1.6
    assert finals[-1].end <= 1.0 + len(speech) / 16000 + 1.0
    assert all(p.id and p.text for p in finals)


def test_hallucination_filtered():
    finals = []
    live = LiveTranscriber(FakeTranscriber(texts=["시청해주셔서 감사합니다."] * 20), StreamingVAD(),
                           on_partial=lambda t: None, on_final=finals.append)
    feed(live, np.concatenate([wav(FIXTURES / "korean-10s.wav"), np.zeros(32000, np.float32)]))
    assert finals == []


class NoisyVAD:
    """실제 감지기처럼 소음을 들을수록 상태가 쌓인다. 약 13초 넘게 쌓이면 또렷한 말도 놓친다."""

    def __init__(self):
        self.noise = self.resets = 0

    def reset(self):
        self.noise = 0
        self.resets += 1

    def prob(self, chunk):
        if abs(chunk).max() > 0.5:
            return 0.95 if self.noise < 400 else 0.01
        self.noise += 1
        return 0.01


def sound(level, chunks):
    return np.full(512 * chunks, level, np.float32)


def test_speech_after_long_noise_is_heard():
    """소음이 30초 이어진 뒤의 말도 놓치지 않는다."""
    finals = []
    live = LiveTranscriber(FakeTranscriber(), NoisyVAD(), on_partial=lambda t: None, on_final=finals.append)
    feed(live, np.concatenate([sound(0.1, 940), sound(0.9, 40), sound(0.1, 40)]))
    assert len(finals) == 1
    assert 29.0 <= finals[0].start <= 30.5


def test_vad_state_kept_while_speaking_and_short_pause():
    """말하는 중과 짧은 쉼(약 3초)에는 감지 상태를 비우지 않는다."""
    vad = NoisyVAD()
    live = LiveTranscriber(FakeTranscriber(), vad, on_partial=lambda t: None, on_final=lambda p: None)
    feed(live, np.concatenate([sound(0.1, 90), sound(0.9, 300), sound(0.1, 90), sound(0.9, 40), sound(0.1, 40)]))
    assert vad.resets == 0


def test_vad_reset_does_not_cut_starting_word():
    """5초가 되기 직전에 시작한 말은 끊지 않는다."""
    vad, finals = NoisyVAD(), []
    live = LiveTranscriber(FakeTranscriber(), vad, on_partial=lambda t: None, on_final=finals.append)
    feed(live, np.concatenate([sound(0.1, 155), sound(0.9, 40), sound(0.1, 40)]))
    assert vad.resets == 0 and len(finals) == 1


def test_edit_preserves_original():
    p = Paragraph.new(1.0, 3.0, "원래 인식 결과")
    p.edit("고친 문장")
    assert p.text == "원래 인식 결과"
    assert p.edited_text == "고친 문장"
    assert p.effective_text == "고친 문장"


def test_journal_recovery(app_home):
    store = RecordStore()
    record = store.create()
    for i in range(3):
        record.append_paragraph(Paragraph.new(i, i + 1, f"문장 {i}"))
    # 스냅샷은 저장하지 않은 상태에서 강제 종료, 저널 끝에 깨진 줄
    with open(record.folder / "transcript-journal.jsonl", "a", encoding="utf-8") as handle:
        handle.write('{"id": "broken"')
    reopened = RecordStore().open(record.id)  # 디스크에서 다시 읽는다
    assert [p.text for p in reopened.paragraphs] == ["문장 0", "문장 1", "문장 2"]


def test_record_snapshot_is_json(app_home):
    record = RecordStore().create()
    record.append_paragraph(Paragraph.new(0, 1, "하나"))
    record.save()
    data = json.loads((record.folder / "record.json").read_text(encoding="utf-8"))
    assert data["schema"] == 1 and data["paragraphs"][0]["text"] == "하나"
    assert (record.folder / "전사 전체.txt").read_text(encoding="utf-8").strip().endswith("하나")


def test_record_times_are_saved_as_numbers(qtbot, app_home):
    """만든 시각·마친 시각은 time.time() 숫자로 저장한다. 글자로 저장하면 뒤 번호(P26)의 기록 목록이 정렬하지 못한다."""
    from lecture_helper.session import LectureController
    mic = FakeSource("mic", np.zeros(16000, np.float32))
    services = make_services(make_sources=lambda settings: [mic], make_engine=lambda settings: FakeTranscriber(),
                             make_echo_canceller=lambda settings: None)
    before = time.time()
    controller = LectureController(services, threaded=False)
    record = controller.new_record()
    controller.start()
    controller.stop()
    data = json.loads((record.folder / "record.json").read_text(encoding="utf-8"))
    for key in ("created_at", "closed_at"):
        assert isinstance(data[key], (int, float)), f"record.json의 {key}는 time.time() 숫자여야 한다: {data[key]!r}"
        assert before - 1 <= data[key] <= time.time() + 1
    assert RecordStore().open(record.id).created_at == data["created_at"]


def window_with_record(qtbot):
    from lecture_helper.ui.main_window import MainWindow
    window = MainWindow(make_services())
    qtbot.addWidget(window)
    return window


def test_transcript_strip_five_lines(qtbot):
    window = window_with_record(qtbot)
    strip = window.findChild(QWidget, "transcriptStrip")
    for i in range(8):
        strip.add_final(Paragraph.new(i, i + 1, f"문장 {i}"))
    strip.set_partial("인식 중")
    strip.flush()
    lines = strip.visible_lines()
    assert len(lines) == 5 and lines[-1] == "인식 중" and lines[0] == "문장 4"
    toggle = window.findChild(QPushButton, "transcriptStripToggle")
    toggle.click()
    assert strip.is_open() is False
    assert window.services.settings.ui["transcript_strip_open"] is False


def test_copy_all_transcript(qtbot):
    window = window_with_record(qtbot)
    view = window.findChild(QWidget, "fullTranscriptTab")
    view.set_paragraphs([Paragraph.new(i, i + 1, f"문장 {i}") for i in range(30)])
    view.set_partial("마지막 인식 중")
    window.findChild(QPushButton, "copyTranscriptButton").click()
    text = QGuiApplication.clipboard().text()
    assert "문장 0" in text and "문장 29" in text and "마지막 인식 중" in text


def test_ui_throttle(qtbot):
    window = window_with_record(qtbot)
    strip = window.findChild(QWidget, "transcriptStrip")
    strip.render_count = 0
    timer = QElapsedTimer()
    timer.start()
    for i in range(1000):
        strip.set_partial(f"부분 {i}")
    while timer.elapsed() < 1000:
        QCoreApplication.processEvents()
    assert 1 <= strip.render_count <= 5


def test_device_lost_pauses(qtbot, app_home):
    from lecture_helper.session import LectureController
    mic = FakeSource("mic", wav(FIXTURES / "korean-10s.wav"))
    services = make_services(make_sources=lambda settings: [mic], make_engine=lambda settings: FakeTranscriber())
    controller = LectureController(services, threaded=False)
    errors = []
    controller.error.connect(errors.append)
    controller.new_record()
    controller.start()
    mic.push(2.0)
    controller.process_pending()
    mic.fail()
    controller.process_pending()
    assert controller.state == "paused"
    assert "입력 장치가 연결 해제되어 일시정지했습니다" in errors[-1]


def test_controller_records_paragraphs(qtbot, app_home):
    from lecture_helper.session import LectureController
    mic = FakeSource("mic", np.concatenate([wav(FIXTURES / "korean-10s.wav"), np.zeros(32000, np.float32)]))
    services = make_services(make_sources=lambda settings: [mic], make_engine=lambda settings: FakeTranscriber())
    controller = LectureController(services, threaded=False)
    got = []
    controller.paragraph.connect(got.append)
    controller.new_record()
    controller.start()
    mic.push(10.0)
    controller.process_pending()
    controller.stop()
    assert got and controller.record.paragraphs
    journal = (controller.record.folder / "transcript-journal.jsonl").read_text(encoding="utf-8")
    assert got[0].id in journal


import pytest


@pytest.mark.real
def test_real_whisper_live_pipeline(real_models_dir, monkeypatch):
    monkeypatch.setenv("LECTURE_HELPER_HOME", str(real_models_dir.parent))
    from lecture_helper.asr.engine import load_engine
    finals = []
    live = LiveTranscriber(load_engine(), StreamingVAD(), on_partial=lambda t: None, on_final=finals.append)
    feed(live, np.concatenate([np.zeros(8000, np.float32), wav(FIXTURES / "korean-10s.wav"), np.zeros(32000, np.float32)]))
    text = " ".join(p.text for p in finals)
    words = (FIXTURES / "korean-10s.txt").read_text(encoding="utf-8").split()
    assert sum(w in text for w in words) >= 2, text


def _transcribe_threads(before):
    import threading
    return [t for t in threading.enumerate() if t.name == "lecture-transcribe" and t.is_alive() and t not in before]


def test_threaded_device_loss_then_restart_keeps_one_worker(qtbot, app_home):
    import threading
    from lecture_helper.session import DEVICE_LOST_MESSAGE, LectureController
    pcm = np.concatenate([np.zeros(16000, np.float32), wav(FIXTURES / "korean-10s.wav"), np.zeros(32000, np.float32)])
    mic = FakeSource("mic", pcm)
    services = make_services(make_sources=lambda settings: [mic], make_engine=lambda settings: FakeTranscriber())
    controller = LectureController(services)
    errors, got = [], []
    controller.error.connect(errors.append)
    controller.paragraph.connect(got.append)
    before = set(threading.enumerate())
    controller.new_record()
    controller.start()
    mic.push(0.5)
    mic.fail()
    qtbot.waitUntil(lambda: controller.state == "paused" and bool(errors), timeout=5000)
    assert errors == [DEVICE_LOST_MESSAGE]
    controller.start()
    try:
        qtbot.wait(300)
        assert controller.state == "recording"
        assert len(_transcribe_threads(before)) == 1
        mic.push(12.0)
        qtbot.waitUntil(lambda: bool(got), timeout=10000)
    finally:
        controller.pause()
    assert controller.state == "paused"
    assert not _transcribe_threads(before)


class MissingModelEngine:
    """첫 전사에서 모델이 없다고 알린다."""

    def transcribe(self, pcm, sample_rate=16000):
        from lecture_helper.asr.engine import PREPARE_MESSAGE, ModelMissingError
        raise ModelMissingError(PREPARE_MESSAGE)


def test_pipeline_error_pauses_with_message(qtbot, app_home):
    import threading
    from lecture_helper.asr.engine import PREPARE_MESSAGE
    from lecture_helper.session import LectureController
    mic = FakeSource("mic", wav(FIXTURES / "korean-10s.wav"))
    services = make_services(make_sources=lambda settings: [mic], make_engine=lambda settings: MissingModelEngine())
    controller = LectureController(services)
    errors = []
    controller.error.connect(errors.append)
    before = set(threading.enumerate())
    controller.new_record()
    controller.start()
    mic.push(4.0)
    try:
        qtbot.waitUntil(lambda: controller.state == "paused", timeout=5000)
    finally:
        controller.pause()
    assert errors == [PREPARE_MESSAGE]
    assert mic.running is False
    assert not _transcribe_threads(before)
    controller.start()  # 다시 시작할 수 있다
    assert controller.state == "recording"
    controller.pause()


def test_stop_only_while_recording_or_paused(qtbot, app_home):
    from lecture_helper.session import LectureController
    mic = FakeSource("mic", np.zeros(16000, np.float32))
    services = make_services(make_sources=lambda settings: [mic], make_engine=lambda settings: FakeTranscriber(),
                             make_echo_canceller=lambda settings: None)
    controller = LectureController(services, threaded=False)
    states = []
    controller.state_changed.connect(states.append)
    record = controller.new_record()
    controller.stop()  # 녹음 전에는 아무 일도 하지 않는다
    assert controller.state == "idle" and record.closed_at is None
    controller.start()
    controller.stop()
    closed = record.closed_at
    states.clear()
    controller.stop()  # 두 번 눌러도 한 번만 끝낸다
    assert states == [] and record.closed_at == closed
    controller.open_record(record)  # 예전 기록을 다시 열고 종료를 눌러도 그대로다
    controller.stop()
    assert controller.state == "idle" and record.closed_at == closed


def test_control_buttons_follow_state(qtbot, app_home):
    from lecture_helper.ui.main_window import MainWindow
    mic = FakeSource("mic", np.zeros(16000, np.float32))
    window = MainWindow(make_services(make_sources=lambda settings: [mic], make_engine=lambda settings: FakeTranscriber(),
                                      make_echo_canceller=lambda settings: None))
    qtbot.addWidget(window)

    def enabled():
        return tuple(window.findChild(QPushButton, name).isEnabled() for name in ("startButton", "pauseButton", "stopButton"))

    assert enabled() == (True, False, False)
    window.controller.start()
    assert enabled() == (False, True, True)
    window.controller.pause()
    assert enabled() == (True, False, True)
    window.controller.stop()
    assert enabled() == (True, False, False)


def test_recovered_record_resumes_after_last_paragraph(qtbot, app_home):
    from lecture_helper.session import LectureController
    record = RecordStore().create()
    record.append_paragraph(Paragraph.new(0, 4, "스냅샷에 있는 문장"))
    record.save()  # 녹음 중 저장: 시계(elapsed)는 일시정지 때만 쓴다
    record.append_paragraph(Paragraph.new(4, 9.5, "저널에만 있는 문장"))  # 그리고 강제 종료
    reopened = RecordStore().open(record.id)
    assert reopened.elapsed >= 9.5
    mic = FakeSource("mic", np.concatenate([wav(FIXTURES / "korean-10s.wav"), np.zeros(32000, np.float32)]))
    services = make_services(make_sources=lambda settings: [mic], make_engine=lambda settings: FakeTranscriber(),
                             make_echo_canceller=lambda settings: None)
    controller = LectureController(services, threaded=False)
    controller.open_record(reopened)
    controller.start()
    mic.push(12.0)
    controller.process_pending()
    controller.stop()
    new = [p for p in reopened.paragraphs if p.text.startswith("가짜 문장")]
    assert new and min(p.start for p in new) >= 9.5  # 이어 녹음한 전사가 복구한 문단과 겹치지 않는다


@pytest.mark.skipif(sys.platform != "darwin", reason="Mac 컴퓨터 소리")
def test_mac_system_audio_class_defined_once():
    """같은 실행에서 녹음을 두 번 시작해도 소리 받는 Objective-C 클래스를 다시 정의하지 않는다."""
    from lecture_helper.audio import loopback_mac
    first = loopback_mac.output_class()
    assert loopback_mac.output_class() is first
    assert first.alloc().init() is not None and first.alloc().init() is not None  # 시작마다 새 받는 쪽
