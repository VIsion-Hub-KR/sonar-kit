import json

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QPlainTextEdit, QPushButton

from lecture_helper.features.notes import NotesModel
from lecture_helper.store import Paragraph, RecordStore


def panel_for(qtbot, now=75.0):
    from lecture_helper.ui.notes_panel import NotesPanel
    record = RecordStore().create()
    for i in range(6):
        record.append_paragraph(Paragraph.new(i * 20, i * 20 + 20, f"{i}번째 강의 문장"))
    record.save()
    panel = NotesPanel(clock=lambda: now)
    qtbot.addWidget(panel)
    panel.bind(record)
    panel.show()
    return panel, record


def test_cmd_enter_new_timed_note(qtbot):
    panel, record = panel_for(qtbot)
    qtbot.keyClick(panel, Qt.Key_Return, Qt.ControlModifier)
    notes = panel.model.visible()
    assert len(notes) == 1 and notes[0].at == 75.0
    editor = panel.editor_for(notes[0].id)
    assert panel.window().focusWidget() is editor  # 창이 비활성이어도 다음 입력 위치


def test_cmd_backspace_deletes_empty(qtbot):
    panel, record = panel_for(qtbot)
    empty = panel.add_note()
    filled = panel.add_note()
    panel.editor_for(filled.id).setPlainText("내용 있음")
    for note in (empty, filled):
        editor = panel.editor_for(note.id)
        editor.setFocus()
        qtbot.keyClick(editor, Qt.Key_Backspace, Qt.ControlModifier)
    assert [n.id for n in panel.model.visible()] == [filled.id]


def test_undo_redo_sequence():
    model = NotesModel()
    a = model.add(10.0)
    model.update(a.id, "첫 메모")
    b = model.add(20.0)
    model.delete(b.id)
    assert [n.markdown for n in model.visible()] == ["첫 메모"]
    model.undo()                        # 삭제 취소
    assert [n.id for n in model.visible()] == [a.id, b.id] and model.find(b.id).at == 20.0
    model.undo()                        # b 생성 취소
    model.undo()                        # 편집 취소
    assert model.find(a.id).markdown == ""
    model.undo()                        # a 생성 취소
    assert model.visible() == []
    model.redo()
    model.redo()
    assert model.find(a.id).markdown == "첫 메모" and model.find(a.id).at == 10.0


def test_time_edit_with_context(qtbot):
    from lecture_helper.ui.notes_panel import NoteTimeDialog
    panel, record = panel_for(qtbot)
    note = panel.add_note()
    dialog = NoteTimeDialog(record, note.at)
    qtbot.addWidget(dialog)
    shown = dialog.context_text()
    assert "3번째 강의 문장" in shown and "4번째 강의 문장" in shown
    dialog.set_seconds(64)
    assert dialog.seconds() == 64


def test_typing_does_not_save_record(qtbot, monkeypatch):
    panel, record = panel_for(qtbot)
    saves = []
    monkeypatch.setattr(type(record), "save", lambda self: saves.append(1))
    note = panel.add_note()
    editor = panel.editor_for(note.id)
    editor.setFocus()
    qtbot.keyClicks(editor, "abcdefghij" * 8)  # 테스트 도구는 한글 키 입력을 흉내 내지 못한다
    qtbot.wait(700)
    assert saves == []
    autosave = json.loads((record.folder / "notes-autosave.json").read_text(encoding="utf-8"))
    assert autosave["notes"][0]["markdown"].startswith("abcdefghij")


def test_notes_autosave_recovery(qtbot):
    panel, record = panel_for(qtbot)
    note = panel.add_note()
    panel.editor_for(note.id).setPlainText("강제 종료 전에 쓴 메모")
    qtbot.wait(700)
    reopened = RecordStore().open(record.id)  # flush 없이 다시 열기
    model = NotesModel.load(reopened)
    assert [n.markdown for n in model.visible()] == ["강제 종료 전에 쓴 메모"]


def test_flush_writes_record(qtbot):
    panel, record = panel_for(qtbot)
    note = panel.add_note()
    panel.editor_for(note.id).setPlainText("반영")
    panel.flush()
    saved = json.loads((record.folder / "record.json").read_text(encoding="utf-8"))
    assert saved["notes"][0]["markdown"] == "반영"


def test_markdown_visible_formatting(qtbot):
    panel, record = panel_for(qtbot)
    note = panel.add_note()
    editor = panel.editor_for(note.id)
    editor.setPlainText("# 제목\n- **굵게**")
    qtbot.wait(50)
    block = editor.document().firstBlock()
    formats = block.layout().formats()
    assert any(f.format.fontWeight() >= QFont.Bold for f in formats)


def test_panel_buttons(qtbot):
    panel, record = panel_for(qtbot)
    note = panel.add_note()
    assert panel.findChild(QPushButton, "notesUndoButton") is not None
    assert panel.findChild(QPushButton, "noteTimeButton").text() == "01:15"
    panel.findChild(QPushButton, "noteDeleteButton").click()
    assert panel.model.visible() == []
    panel.findChild(QPushButton, "notesUndoButton").click()
    assert [n.id for n in panel.model.visible()] == [note.id]
