from PySide6.QtCore import QMimeData, Qt
from PySide6.QtGui import QTextCursor

from lecture_helper.features import notes
from lecture_helper.store import RecordStore

TEXT = "- 가\n  - 가 하위\n  - [x] 가 체크\n- 나\n- 다"


def test_move_with_children():
    moved, line = notes.move_item(TEXT, 0, +1)
    assert moved == "- 나\n- 가\n  - 가 하위\n  - [x] 가 체크\n- 다" and line == 1


def test_boundary_keeps_selection():
    assert notes.move_item(TEXT, 0, -1) == (TEXT, 0)
    assert notes.move_item(TEXT, 4, +1) == (TEXT, 4)


def test_same_level_only():
    moved, line = notes.move_item(TEXT, 1, +1)   # 하위 항목은 형제끼리만
    assert moved == "- 가\n  - [x] 가 체크\n  - 가 하위\n- 나\n- 다" and line == 2
    assert notes.move_item(TEXT, 2, +1) == (TEXT, 2)  # 부모 밖으로 나가지 않는다


def test_arrow_conversion_rules():
    assert notes.convert_arrow("a ->", 4) == ("a →", 3)
    assert notes.convert_arrow("`a ->", 5) == ("`a ->", 5)          # 코드 안
    assert notes.convert_arrow("```\na ->", 8) == ("```\na ->", 8)  # 코드 블록 안


def editor(qtbot, text=TEXT):
    from lecture_helper.ui.notes_panel import NotesPanel
    panel = NotesPanel(clock=lambda: 3.0)
    qtbot.addWidget(panel)
    panel.bind(RecordStore().create())
    note = panel.add_note()
    ed = panel.editor_for(note.id)
    ed.setPlainText(text)
    panel.show()
    return panel, note, ed


def test_editor_esc_select_and_move(qtbot):
    panel, note, ed = editor(qtbot)
    cursor = ed.textCursor()
    cursor.setPosition(1)
    ed.setTextCursor(cursor)
    qtbot.keyClick(ed, Qt.Key_Escape)
    assert ed.selecting and ed.selected_lines() == (0, 2)
    qtbot.keyClick(ed, Qt.Key_Down, Qt.ControlModifier | Qt.ShiftModifier)
    assert ed.toPlainText().startswith("- 나\n- 가")
    assert ed.selecting  # 이동 뒤에도 선택 유지
    qtbot.keyClick(ed, Qt.Key_Return)
    assert not ed.selecting and ed.toPlainText().startswith("- 나\n- 가")  # Enter는 편집 복귀만
    qtbot.wait(500)
    panel.undo()
    assert panel.editor_for(note.id).toPlainText() == TEXT


def test_typed_arrow_converted_but_not_pasted(qtbot):
    panel, note, ed = editor(qtbot, "")
    qtbot.keyClicks(ed, "a ->")
    assert ed.toPlainText() == "a →"
    data = QMimeData()
    data.setText(" b->c")
    ed.insertFromMimeData(data)
    assert ed.toPlainText() == "a → b->c"
