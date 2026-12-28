from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QLabel, QLineEdit, QPushButton, QTabWidget, QWidget

from helpers import make_services
from lecture_helper.features import live_notes as ln
from lecture_helper.settings import Settings
from lecture_helper.store import Paragraph


def window(qtbot):
    from lecture_helper.ui.main_window import MainWindow
    w = MainWindow(make_services())
    qtbot.addWidget(w)
    record = w.controller.new_record()
    return w, record


def test_find_counts_and_cycles(qtbot):
    w, record = window(qtbot)
    ln.save_blocks(record, [ln.LiveBlock("w1", 0, 50, "자동화 기준", ["자동화 후보", "자동화는 나중에"])])
    w.refresh_live()
    w.open_find()
    bar = w.findChild(QWidget, "findBar")
    field = bar.findChild(QLineEdit, "findInput")
    field.setText("자동화")
    count = bar.findChild(QLabel, "findCountLabel")
    assert count.text() == "1/3"
    qtbot.keyClick(field, Qt.Key_Return)
    assert count.text() == "2/3"
    qtbot.keyClick(field, Qt.Key_Return, Qt.ShiftModifier)
    assert count.text() == "1/3"
    qtbot.keyClick(field, Qt.Key_Escape)
    assert bar.isHidden()


def test_find_in_transcript_tab(qtbot):
    w, record = window(qtbot)
    for i in range(5):
        record.append_paragraph(Paragraph.new(i, i + 1, "보고서 자동화" if i % 2 else "다른 말"))
    w.show_record(record)
    tabs = w.findChild(QTabWidget, "contentTabs")
    tabs.setCurrentIndex(2)
    w.open_find()
    w.findChild(QLineEdit, "findInput").setText("자동화")
    assert w.findChild(QLabel, "findCountLabel").text() == "1/2"


def test_zoom_range_persist(qtbot):
    w, record = window(qtbot)
    w.set_zoom(3.0)
    assert w.zoom == 2.0
    w.set_zoom(0.1)
    assert w.zoom == 0.6
    w.zoom_reset()
    assert w.zoom == 1.0
    w.zoom_in()
    assert abs(Settings.load().zoom - 1.1) < 1e-9
    assert w.font().pointSizeF() > 0


def test_shortcuts_map_and_tooltips(qtbot):
    w, record = window(qtbot)
    keys = {s.key().toString(): s for s in w.findChildren(QShortcut)}
    for key in ("Ctrl+Shift+N", "Ctrl+Shift+S", "Ctrl+Shift+P", "Ctrl+Shift+D", "Ctrl+F", "Ctrl++", "Ctrl+-", "Ctrl+0"):
        assert key in keys, key
    assert keys["Ctrl+Shift+D"].context() == Qt.WindowShortcut  # 앱이 앞에 있을 때만
    native = QKeySequence("Ctrl+Shift+S").toString(QKeySequence.NativeText)
    assert native in w.findChild(QPushButton, "startButton").toolTip()
    states = []
    w.controller.state_changed.connect(states.append)
    keys["Ctrl+Shift+N"].activated.emit()
    assert w.controller.record is not record
