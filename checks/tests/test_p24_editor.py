from PySide6.QtCore import Qt
from PySide6.QtWidgets import QPushButton, QTextBrowser, QTextEdit, QWidget

from helpers import make_services
from lecture_helper.features import live_notes as ln
from lecture_helper.store import Paragraph

SAMPLE = """## 개요

이 강의는 **업무 시스템**을 다룹니다.

### 1. 표와 코드

- 항목 하나
  - 하위 항목

| 항목 | 값 |
|---|---|
| A | 1 |

```python
print("hi")
```
"""


def test_roundtrip_formats(qtbot):
    from lecture_helper.ui.editor import DocEditor
    editor = DocEditor()
    qtbot.addWidget(editor)
    editor.load(SAMPLE)
    out = editor.markdown()
    for part in ("## 개요", "**업무 시스템**", "### 1. 표와 코드", "- 항목 하나", "  - 하위 항목", "|A", "```python",
                 'print("hi")'):
        assert part.replace(" ", "") in out.replace(" ", ""), part
    assert "1\\." not in out


def window(qtbot):
    from lecture_helper.ui.main_window import MainWindow
    w = MainWindow(make_services())
    qtbot.addWidget(w)
    record = w.controller.new_record()
    return w, record


def test_save_last_input(qtbot):
    w, record = window(qtbot)
    record.extra.update(document=SAMPLE, document_state="complete")
    w.show_record(record)
    final = w.findChild(QWidget, "finalDoc")
    final.findChild(QPushButton, "editButton").click()
    editor = final.findChild(QTextEdit, "docEditor")
    assert not editor.isReadOnly()
    cursor = editor.textCursor()
    cursor.movePosition(cursor.MoveOperation.End)
    editor.setTextCursor(cursor)
    editor.insertPlainText("마지막에 쓴 문장")
    final.findChild(QPushButton, "saveButton").click()   # 기다리지 않고 바로 저장
    assert "마지막에 쓴 문장" in record.extra["document"]
    assert "마지막에 쓴 문장" in (record.folder / "강의 노트.md").read_text(encoding="utf-8")
    assert record.extra["document_edited"] is True


def test_edited_live_notes_not_overwritten(qtbot):
    w, record = window(qtbot)
    for i in range(3):
        record.append_paragraph(Paragraph.new(i * 20, i * 20 + 20, f"{i}번째 문장"))
    ln.save_blocks(record, [ln.LiveBlock("w1", 0, 60, "첫 주제", ["가", "나", "다"])])
    w.show_record(record)
    live = w.findChild(QWidget, "liveDoc")
    live.findChild(QPushButton, "editButton").click()
    live.findChild(QTextEdit, "docEditor").setMarkdown("- **내가 고친 주제(00:00 ~ 01:00)**\n  - 내가 쓴 요약")
    live.findChild(QPushButton, "saveButton").click()
    ln.save_blocks(record, ln.blocks_of(record) + [ln.LiveBlock("w2", 60, 110, "새 구간", ["라", "마", "바"])])
    md = w.live_notes.markdown(record)
    assert "내가 쓴 요약" in md and "첫 주제" not in md and "새 구간" in md


def test_left_aligned(qtbot):
    w, record = window(qtbot)
    for name in ("liveNotesView", "finalDocView", "cumulativeView"):
        view = w.findChild(QTextBrowser, name)
        assert not (view.document().defaultTextOption().alignment() & Qt.AlignHCenter)
        assert view.maximumWidth() > 10000  # 가운데 좁은 기둥으로 두지 않는다


def test_stop_keeps_user_edited_final_document(qtbot, monkeypatch, tmp_path):
    import numpy as np
    from PySide6.QtWidgets import QLabel
    from fakes.fake_asr import FakeTranscriber
    from fakes.fake_audio import FakeSource
    from helpers import use_fake_ai
    from lecture_helper.ui.main_window import MainWindow
    use_fake_ai(monkeypatch, tmp_path)
    monkeypatch.setenv("FAKE_AI_SMART", "1")
    mic = FakeSource("mic", np.zeros(16000, np.float32))
    w = MainWindow(make_services(make_sources=lambda s: [mic], make_engine=lambda s: FakeTranscriber(),
                                 make_echo_canceller=lambda s: None))
    qtbot.addWidget(w)
    record = w.controller.new_record()
    record.append_paragraph(Paragraph.new(0, 5, "첫 문장"))
    record.extra.update(document=SAMPLE, document_state="complete", document_edited=True)
    w.show_record(record)
    w.controller.start()
    w.controller.stop()  # 다시 녹음하고 끝내도 직접 고친 문서를 묻지 않고 덮지 않는다
    assert record.extra["document"] == SAMPLE and record.extra["document_state"] != "running"
    assert "직접 고친" in w.findChild(QLabel, "finalErrorLabel").text()
    retry = w.findChild(QPushButton, "finalRetryButton")
    assert not retry.isHidden()
    retry.click()  # 요청하면 다시 만든다
    qtbot.waitUntil(lambda: record.extra.get("document_state") == "complete", timeout=15000)
    assert record.extra["document"].startswith("## 개요") and not record.extra.get("document_edited")


def test_live_edit_keeps_new_blocks_and_pending(qtbot):
    w, record = window(qtbot)
    for i in range(3):
        record.append_paragraph(Paragraph.new(i * 20, i * 20 + 20, f"{i}번째 문장"))
    ln.save_blocks(record, [ln.LiveBlock("w1", 0, 40, "첫 주제", ["가", "나", "다"])])
    w.show_record(record)
    live = w.findChild(QWidget, "liveDoc")
    live.findChild(QPushButton, "editButton").click()
    editor = live.findChild(QTextEdit, "docEditor")
    assert "첫 주제" in editor.toPlainText() and "2번째 문장" not in editor.toPlainText()  # 정리 안 된 전사는 편집하지 않는다
    ln.save_blocks(record, ln.blocks_of(record) + [ln.LiveBlock("w2", 40, 60, "둘째 주제", ["라", "마", "바"])])  # 편집 중 도착
    editor.setMarkdown("- **내가 고친 주제(00:00 ~ 00:40)**\n  - 내가 쓴 요약")
    live.findChild(QPushButton, "saveButton").click()
    record.append_paragraph(Paragraph.new(60, 80, "3번째 문장"))
    md = w.live_notes.markdown(record)
    assert "내가 쓴 요약" in md and "첫 주제" not in md and "둘째 주제" in md
    assert "3번째 문장" in md and md.count("아직 정리하지 않은 전사") == 1
