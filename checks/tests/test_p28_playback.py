import numpy as np
import soundfile as sf
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QComboBox, QPushButton, QTextBrowser, QWidget

from conftest import FIXTURES
from fakes.fake_asr import FakeTranscriber
from fakes.fake_audio import FakeSource, wav
from helpers import make_services
from lecture_helper.features import cumulative as cu
from lecture_helper.features import live_notes as ln
from lecture_helper.features import playback as pb
from lecture_helper.store import Paragraph, RecordStore

BLACK, GRAY = QColor("#111111"), QColor("#9e9e9e")


def window(qtbot):
    from lecture_helper.ui.main_window import MainWindow
    w = MainWindow(make_services())
    qtbot.addWidget(w)
    return w


def record_with_blocks():
    record = RecordStore().create()
    for i in range(4):
        record.append_paragraph(Paragraph.new(10 + i * 50, 60 + i * 50, f"{i}번째 구간의 강의 내용입니다 핵심 {i}"))
    ln.save_blocks(record, [ln.LiveBlock(f"w{i + 1}", 10 + i * 50, 60 + i * 50, f"주제 {i}", [f"요약 {i}가", f"요약 {i}나"])
                            for i in range(4)])
    cu.save_cumulative(record, cu.Cumulative(core=["핵심"], topics=[cu.Topic("t1", "앞 주제", ["가"], ["w1", "w2"]),
                                                                       cu.Topic("t2", "뒤 주제", ["나"], ["w3", "w4"])]))
    record.extra.update(document="## 개요\n\n0번째 구간의 강의 내용입니다\n\n## 요약\n\n### 1. 뒤\n\n- 3번째 구간의 강의 내용입니다 핵심 3\n",
                        document_state="complete")
    record.save()
    return record


def colors(view):
    out = []
    for block in view.blocks():
        if block.text().strip():
            fragment = next(iter(block)).fragment()
            out.append((block.text(), fragment.charFormat().foreground().color().name()))
    return out


def test_speeds(qtbot):
    w = window(qtbot)
    combo = w.findChild(QComboBox, "speedCombo")
    assert [combo.itemData(i) for i in range(combo.count())] == [0.5, 1.0, 1.25, 1.5, 2.0]
    combo.setCurrentIndex(combo.findData(2.0))
    assert w.playback.player.playbackRate() == 2.0
    assert w.findChild(QPushButton, "playButton") is not None and w.findChild(QPushButton, "audioRecordingsButton")


def test_past_blocks_black_future_gray(qtbot):
    w = window(qtbot)
    record = record_with_blocks()
    w.controller.open_record(record)
    w.apply_playback_time(80)  # 10·60 구간은 지났고 110·160은 아직
    live = dict(colors(w.findChild(QTextBrowser, "liveNotesView")))
    assert live["주제 0(00:10 ~ 01:00)"] == BLACK.name() and live["주제 1(01:00 ~ 01:50)"] == BLACK.name()
    assert live["주제 2(01:50 ~ 02:40)"] == GRAY.name() and live["요약 3가"] == GRAY.name()
    w.apply_playback_time(0)
    assert all(c == GRAY.name() for _, c in colors(w.findChild(QTextBrowser, "liveNotesView")))


def test_highlight_all_views(qtbot):
    w = window(qtbot)
    w.controller.open_record(record_with_blocks())
    w.apply_playback_time(80)
    cumulative = dict(colors(w.findChild(QTextBrowser, "cumulativeView")))
    assert cumulative["앞 주제"] == BLACK.name() and cumulative["뒤 주제"] == GRAY.name()
    final = dict(colors(w.findChild(QTextBrowser, "finalDocView")))
    assert final["0번째 구간의 강의 내용입니다"] == BLACK.name()
    assert final["3번째 구간의 강의 내용입니다 핵심 3"] == GRAY.name()


def test_timeline_maps_multiple_files(tmp_path):
    for name, seconds in (("recording-001.wav", 3), ("recording-002.wav", 2)):
        (tmp_path / "recordings").mkdir(exist_ok=True)
        sf.write(tmp_path / "recordings" / name, np.zeros(16000 * seconds, np.float32), 16000)
    timeline = pb.Timeline(tmp_path, [{"file": "recording-001.wav", "start": 0.0},
                                      {"file": "recording-002.wav", "start": 10.0}])
    assert timeline.locate(4.0) == ("recording-001.wav", 3.0)  # 첫 파일 끝을 넘으면 그 끝
    assert timeline.locate(11.5) == ("recording-002.wav", 1.5)
    assert timeline.duration() == 12.0


def test_recordings_offset_saved(qtbot):
    from lecture_helper.session import LectureController
    mic = FakeSource("mic", wav(FIXTURES / "korean-10s.wav"))
    services = make_services(make_sources=lambda s: [mic], make_engine=lambda s: FakeTranscriber(),
                             make_echo_canceller=lambda s: None)
    controller = LectureController(services, threaded=False)
    controller.new_record()
    controller.start()
    mic.push(2.0)
    controller.process_pending()
    controller.pause()
    controller.start()
    mic.push(1.0)
    controller.process_pending()
    controller.stop()
    entries = controller.record.extra["recordings"]
    assert [e["file"] for e in entries] == ["recording-001.wav", "recording-002.wav"]
    assert entries[0]["start"] == 0.0 and abs(entries[1]["start"] - 2.0) < 0.2
