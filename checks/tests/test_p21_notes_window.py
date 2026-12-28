from PySide6.QtCore import Qt
from PySide6.QtWidgets import QPushButton, QWidget

from helpers import make_services
from lecture_helper.settings import Settings


def window(qtbot):
    from lecture_helper.ui.main_window import MainWindow
    w = MainWindow(make_services())
    qtbot.addWidget(w)
    w.controller.new_record()
    return w


def test_detach_reattach_same_editor(qtbot):
    w = window(qtbot)
    note = w.notes_panel.add_note()
    model = w.notes_panel.model
    w.notes_panel.findChild(QPushButton, "notesDetachButton").click()
    floating = w.findChild(QWidget, "notesWindow") or w.notes_window
    assert floating.objectName() == "notesWindow" and w.notes_panel.window() is floating
    assert w.notes_panel.model is model and note.id in w.notes_panel.widgets
    floating.findChild(QPushButton, "notesReattachButton").click()
    assert w.notes_panel.window() is w and w.notes_panel.model is model


def test_pin_toggle_persist(qtbot):
    w = window(qtbot)
    w.detach_notes()
    floating = w.notes_window
    pin = floating.findChild(QPushButton, "notesPinButton")
    assert floating.windowFlags() & Qt.WindowStaysOnTopHint and floating.pinned
    assert "#d32f2f" in pin.styleSheet()          # 고정 = 빨간 핀
    pin.click()
    assert not (floating.windowFlags() & Qt.WindowStaysOnTopHint) and not floating.pinned
    assert "#9e9e9e" in pin.styleSheet()          # 고정 안 함 = 회색 핀
    assert Settings.load().ui["notes_pinned"] is False


def test_follows_record(qtbot):
    w = window(qtbot)
    w.detach_notes()
    record = w.controller.new_record()
    assert w.notes_panel.record is record


def test_notes_window_excluded_from_capture(qtbot, monkeypatch):
    calls = []
    monkeypatch.setattr("lecture_helper.screen.exclude.exclude_from_capture", lambda widget: calls.append(widget))
    w = window(qtbot)
    w.detach_notes()
    floating = w.notes_window
    qtbot.waitUntil(lambda: floating in calls, timeout=2000)  # 따로 띄운 메모 창도 화면 캡처에서 뺀다
    before = calls.count(floating)
    floating.findChild(QPushButton, "notesPinButton").click()  # 핀을 바꾸면 창이 새로 만들어진다
    qtbot.waitUntil(lambda: calls.count(floating) > before, timeout=2000)  # 새 창에도 다시 적용한다
