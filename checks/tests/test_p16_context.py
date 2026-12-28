import json

import numpy as np
from PySide6.QtWidgets import QPlainTextEdit, QPushButton

from fakes.fake_asr import FakeTranscriber
from fakes.fake_audio import FakeSource
from helpers import make_services, read_log, use_fake_ai
from lecture_helper.ai.connections import Connections
from lecture_helper.ai.jobs import AIJobs
from lecture_helper.features import live_notes as ln
from lecture_helper.features import questions as qs
from lecture_helper.settings import Settings
from lecture_helper.store import Paragraph, RecordStore


def test_context_saved_and_goal_per_record(qtbot):
    from lecture_helper.ui.settings_dialog import SettingsDialog
    services = make_services()
    record = RecordStore().create()
    dialog = SettingsDialog(services.settings, services, record=record)
    qtbot.addWidget(dialog)
    dialog.findChild(QPlainTextEdit, "contextEdit").setPlainText("나는 1인 기업을 운영한다")
    dialog.findChild(QPlainTextEdit, "goalEdit").setPlainText("자동화 기준을 배우고 싶다")
    dialog.findChild(QPushButton, "settingsApplyButton").click()
    assert Settings.load().context == "나는 1인 기업을 운영한다"
    again = RecordStore().open(record.id)
    assert again.extra["goal"] == "자동화 기준을 배우고 싶다"


def test_context_only_for_questions(monkeypatch, tmp_path, qtbot):
    record = RecordStore().create()
    record.extra["goal"] = "자동화 기준"
    for i in range(5):
        record.append_paragraph(Paragraph.new(i * 12, i * 12 + 12, f"{i}번째 문장입니다"))
    log = use_fake_ai(monkeypatch, tmp_path, responses=['{"windows": []}'])
    settings = Settings(context="나는 1인 기업을 운영한다")
    engine = ln.LiveNotesEngine(AIJobs(Connections(settings), threaded=False), lambda: record, settings)
    engine.update(now=63)
    prompt = read_log(log)[0]["prompt"]
    payload = json.loads(prompt.split("입력:\n", 1)[1])
    assert payload["user_context"] == {"profile": "나는 1인 기업을 운영한다", "goal": "자동화 기준"}
    assert "사용자 맥락은 questions에만" in prompt
    assert all("1인 기업" not in json.dumps(w, ensure_ascii=False) for w in payload["windows"])


def test_context_key_changes_with_context():
    assert qs.context_key("a", "b") != qs.context_key("a2", "b")


def controller_with_sources(qtbot):
    from lecture_helper.session import LectureController
    starts = []

    def sources(settings):
        starts.append(settings.mic_device)
        return [FakeSource("mic", np.zeros(16000, np.float32))]

    services = make_services(make_sources=sources, make_engine=lambda s: FakeTranscriber(),
                             make_echo_canceller=lambda s: None)
    controller = LectureController(services, threaded=False)
    controller.new_record()
    controller.start()
    return controller, starts


def test_context_change_no_reconnect(qtbot):
    controller, starts = controller_with_sources(qtbot)
    controller.services.settings.context = "새 맥락"
    controller.apply_settings({"context"})
    assert len(starts) == 1 and controller.state == "recording"


def test_device_change_reconnects(qtbot):
    controller, starts = controller_with_sources(qtbot)
    record = controller.record
    controller.services.settings.mic_device = "1"
    controller.apply_settings({"mic_device"})
    assert starts == [None, "1"] and controller.state == "recording" and controller.record is record
