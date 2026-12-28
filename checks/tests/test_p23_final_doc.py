import json

from PySide6.QtWidgets import QLabel, QPushButton, QTabWidget, QTextBrowser

from helpers import make_services, read_log, use_fake_ai
from lecture_helper.ai.connections import Connections
from lecture_helper.ai.jobs import AIJobs
from lecture_helper.features import cumulative as cu
from lecture_helper.features import final_doc as fd
from lecture_helper.features import title as tt
from lecture_helper.features.notes import NotesModel
from lecture_helper.settings import Settings
from lecture_helper.store import DEFAULT_TITLE, Paragraph, RecordStore

GOOD = """## 개요

반복 업무를 시스템으로 바꾸는 순서를 다룹니다.

## 주요 학습 포인트

- **현재 업무부터 적습니다**: 실제 행동을 먼저 정리합니다.

## 요약

### 1. 업무를 적고 반복을 찾기

- **반복 업무**: 매주 같은 보고서는 자동화 후보입니다.
"""


def make_record():
    record = RecordStore().create()
    for i in range(4):
        record.append_paragraph(Paragraph.new(i * 30, i * 30 + 30, f"{i}번째 강의 문장입니다"))
    cu.save_cumulative(record, cu.Cumulative(core=["반복 업무를 찾는다"], topics=[cu.Topic("t1", "자동화 순서", ["가"], ["w1"])]))
    record.extra["goal"] = "비밀 목표"
    record.save()
    notes = NotesModel()
    note = notes.add(65.0)
    notes.update(note.id, "**여기가 중요**")
    return record, notes


def test_prompt_has_full_transcript_and_notes():
    record, notes = make_record()
    prompt = fd.build_final_prompt(record, notes)
    transcript = prompt.split("<Transcript>")[1].split("</Transcript>")[0]
    assert all(f"{i}번째 강의 문장입니다" in transcript for i in range(4))
    assert "01:05" in prompt and "**여기가 중요**" in prompt
    assert "자동화 순서" in prompt and "비밀 목표" not in prompt


def test_validate_structure():
    assert fd.validate_final(GOOD) == []
    for bad in [GOOD.replace("## 개요", "# 개요"), GOOD + "\n---\n", GOOD.replace("### 1.", "### "),
                GOOD + "\n- 강사는 자동화를 설명합니다(01:20)", "```markdown\n" + GOOD + "\n```",
                GOOD.replace("## 주요 학습 포인트", "## 학습")]:
        assert fd.validate_final(bad), bad


def test_too_long_fails_without_truncation(monkeypatch):
    record, notes = make_record()
    monkeypatch.setattr(fd, "MAX_TRANSCRIPT_CHARS", 50)
    try:
        fd.build_final_prompt(record, notes)
    except fd.TooLongError as error:
        assert "너무 길어" in str(error)
    else:
        raise AssertionError("잘라서 보내면 안 된다")


def engine(monkeypatch, tmp_path, responses, threaded=False):
    log = use_fake_ai(monkeypatch, tmp_path, responses=responses)
    return fd.FinalDocEngine(AIJobs(Connections(Settings()), threaded=threaded)), log


def test_generate_saves_document_and_title(monkeypatch, tmp_path, qtbot):
    record, notes = make_record()
    eng, log = engine(monkeypatch, tmp_path, [GOOD, '{"title": "반복 업무를 자동화 후보로 고르는 순서"}'])
    eng.generate(record, notes)
    assert record.extra["document_state"] == "complete"
    assert (record.folder / "강의 노트.md").read_text(encoding="utf-8").startswith("## 개요")
    assert record.title == "반복 업무를 자동화 후보로 고르는 순서"
    assert len(read_log(log)) == 2


def test_failure_shows_reason_and_retry(monkeypatch, tmp_path, qtbot):
    record, notes = make_record()
    eng, log = engine(monkeypatch, tmp_path, ["# 잘못된 문서", "# 또 잘못", '{"title": "실패해도 생기는 제목"}', GOOD])
    eng.generate(record, notes)
    assert record.extra["document_state"] == "failed" and record.extra["document_error"]
    assert "다시 요청" in read_log(log)[1]["prompt"]
    assert record.title == "실패해도 생기는 제목"  # 녹음 종료 뒤 제목은 문서 실패와 따로 생긴다
    eng.generate(record, notes)
    assert record.extra["document_state"] == "complete"


def test_title_replaces_default_only(monkeypatch, tmp_path, qtbot):
    record, notes = make_record()
    record.title = "내가 정한 제목"
    eng, log = engine(monkeypatch, tmp_path, [GOOD, '{"title": "자동 제목"}'])
    eng.generate(record, notes)
    assert record.title == "내가 정한 제목"
    assert tt.valid_title("자동 제목") and not tt.valid_title(DEFAULT_TITLE) and not tt.valid_title("# 제목")


def test_switch_record_keeps_generating(monkeypatch, tmp_path, qtbot):
    record, notes = make_record()
    eng, log = engine(monkeypatch, tmp_path, [GOOD, '{"title": "제목입니다 둘"}'], threaded=True)
    eng.generate(record, notes)
    other = RecordStore().create()  # 다른 기록을 연다
    qtbot.waitUntil(lambda: RecordStore().open(record.id).title == "제목입니다 둘", timeout=15000)  # 제목까지 끝
    assert "document" not in RecordStore().open(other.id).extra


def test_final_tab_and_retry_widgets(qtbot):
    from lecture_helper.ui.main_window import MainWindow
    w = MainWindow(make_services())
    qtbot.addWidget(w)
    tabs = w.findChild(QTabWidget, "contentTabs")
    assert [tabs.tabText(i) for i in range(tabs.count())] == ["실시간 기록", "누적 요약", "전체 전사", "최종 문서"]
    assert w.findChild(QTextBrowser, "finalDocView") is not None
    record = w.controller.new_record()
    record.extra.update(document_state="failed", document_error="형식 오류")
    w.show_record(record)
    assert not w.findChild(QPushButton, "finalRetryButton").isHidden()
    assert "형식 오류" in w.findChild(QLabel, "finalErrorLabel").text()


import pytest


@pytest.mark.real
def test_real_codex_final_document():
    from test_p09_live_notes import lecture_paragraphs
    record = RecordStore().create()
    for p in lecture_paragraphs():
        record.append_paragraph(p)
    notes = NotesModel()
    note = notes.add(30.0)
    notes.update(note.id, "판단과 기록을 나누는 기준이 중요")
    fd.FinalDocEngine(AIJobs(Connections(Settings()), threaded=False)).generate(record, notes)
    assert record.extra["document_state"] == "complete", record.extra.get("document_error")
    print(record.title)
    print(record.extra["document"])
