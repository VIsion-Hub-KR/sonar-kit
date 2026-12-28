import json
import subprocess

import numpy as np
import pytest

from conftest import FIXTURES
from fakes.fake_asr import FakeTranscriber
from helpers import read_log, use_fake_ai
from lecture_helper.ai.connections import Connections
from lecture_helper.ai.jobs import AIJobs
from lecture_helper.audio.vad import StreamingVAD
from lecture_helper.features import audio_import as ai
from lecture_helper.features.final_doc import FinalDocEngine
from lecture_helper.features.live_notes import LiveNotesEngine, blocks_of
from lecture_helper.settings import Settings
from lecture_helper.store import RecordStore


def convert(tmp_path, suffix, seconds=None):
    import imageio_ffmpeg
    out = tmp_path / f"강의 녹음{suffix}"
    args = [imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-y", "-i", str(FIXTURES / "korean-10s.wav")]
    subprocess.run(args + [str(out)], check=True)
    return out


@pytest.mark.parametrize("suffix", [".wav", ".mp3", ".m4a"])
def test_import_formats(tmp_path, suffix):
    pcm = ai.decode(convert(tmp_path, suffix))
    assert abs(pcm.size / 16000 - 7.93) < 0.15


def test_decode_hides_console_window_on_windows(monkeypatch, tmp_path):
    import sys
    import imageio_ffmpeg
    calls = []

    class Done:
        returncode, stdout, stderr = 0, np.zeros(4, np.float32).tobytes(), b""

    monkeypatch.setattr(ai.subprocess, "run", lambda args, **kwargs: calls.append(kwargs) or Done())
    monkeypatch.setattr(imageio_ffmpeg, "get_ffmpeg_exe", lambda: "ffmpeg")
    monkeypatch.setattr(sys, "platform", "win32")
    ai.decode(tmp_path / "강의.mp3")
    assert calls[0].get("creationflags") == 0x08000000  # ffmpeg도 검은 콘솔 창 없이 돈다


def long_lecture(tmp_path):
    import soundfile as sf
    speech, _ = sf.read(FIXTURES / "korean-10s.wav", dtype="float32")
    gap = np.zeros(16000, np.float32)
    path = tmp_path / "주간 회의 녹음.wav"
    sf.write(path, np.concatenate([np.concatenate([speech, gap]) for _ in range(10)]), 16000)
    return path


def importer(monkeypatch, tmp_path, responses=None):
    log = use_fake_ai(monkeypatch, tmp_path)
    monkeypatch.setenv("FAKE_AI_SMART", "1")
    jobs = AIJobs(Connections(Settings()), threaded=False)
    return ai.AudioImporter(RecordStore(), lambda: FakeTranscriber(), StreamingVAD, LiveNotesEngine(jobs, lambda: None),
                            FinalDocEngine(jobs), threaded=False), log


def window_reply(prompt_payload):
    return json.dumps({"windows": [{"id": w["id"], "topic": "회의 진행 순서와 결정 기준",
                                    "bullets": ["가 기준", "나 기준", "다 기준"]} for w in prompt_payload],
                       "summary": ["회의 결정 기준"], "cumulative_topic_updates": []}, ensure_ascii=False)


GOOD_DOC = "## 개요\n\n회의입니다.\n\n## 주요 학습 포인트\n\n- **기준**: 있음\n\n## 요약\n\n### 1. 결정 기준\n\n- **가**: 나\n"


def test_import_creates_record(monkeypatch, tmp_path, qtbot):
    imp, log = importer(monkeypatch, tmp_path)
    record = imp.run(long_lecture(tmp_path))
    assert record.paragraphs and all(p.source == "import" for p in record.paragraphs)
    assert (record.folder / "imports" / "주간 회의 녹음.wav").exists()
    assert (record.folder / "recordings" / "recording-001.wav").exists()
    assert record.extra["audio_import"]["state"] == "complete"


def test_title_after_summary(monkeypatch, tmp_path, qtbot):
    imp, log = importer(monkeypatch, tmp_path)
    record = imp.run(long_lecture(tmp_path))
    prompts = [e["prompt"] for e in read_log(log)]
    title_index = next(i for i, p in enumerate(prompts) if "기록 제목" in p)
    final_index = next(i for i, p in enumerate(prompts) if "<Transcript>" in p)
    assert final_index < title_index  # 짧은 조각이 아니라 요약·문서가 끝난 뒤에 제목을 만든다
    assert all(b.end <= record.paragraphs[-1].end + 1 for b in blocks_of(record)) and blocks_of(record)
    assert record.title == "가짜 AI가 정한 내용 제목"


def test_filename_title_until_content_title(monkeypatch, tmp_path, qtbot):
    imp, log = importer(monkeypatch, tmp_path)
    imp.final = None  # 문서·제목 단계 없이
    record = imp.run(long_lecture(tmp_path), summarize=False)
    assert record.title == "주간 회의 녹음"


def test_cancel_keeps_done_paragraphs(monkeypatch, tmp_path, qtbot):
    imp, log = importer(monkeypatch, tmp_path)
    imp.on_paragraph = lambda p: imp.cancel()
    record = imp.run(long_lecture(tmp_path), summarize=False)
    assert record.extra["audio_import"]["state"] == "cancelled"
    assert 1 <= len(record.paragraphs) < 10


def test_window_import_opens_record(monkeypatch, tmp_path, qtbot):
    from PySide6.QtWidgets import QPushButton
    from helpers import make_services
    from lecture_helper.ui.main_window import MainWindow
    use_fake_ai(monkeypatch, tmp_path)
    monkeypatch.setenv("FAKE_AI_SMART", "1")
    w = MainWindow(make_services(make_engine=lambda s: FakeTranscriber()))
    qtbot.addWidget(w)
    assert w.findChild(QPushButton, "importAudioButton") is not None
    w.import_audio(long_lecture(tmp_path), threaded=False)
    qtbot.waitUntil(lambda: w.controller.record.title == "가짜 AI가 정한 내용 제목", timeout=20000)
    assert w.findChild(QPushButton, "importAudioButton").text() == "음성 파일 가져오기"
    assert w.controller.record.extra["audio_import"]["state"] == "complete"
