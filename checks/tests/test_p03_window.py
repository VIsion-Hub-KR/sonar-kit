from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QCheckBox, QComboBox, QLabel, QPushButton, QWidget

from helpers import make_services
from lecture_helper.settings import Settings
from lecture_helper.ui.main_window import MainWindow
from lecture_helper.ui.settings_dialog import SettingsDialog


def find(window, cls, name):
    widget = window.findChild(cls, name)
    assert widget is not None, f"{name} 없음"
    return widget


def test_main_window_widgets(qtbot):
    window = MainWindow(make_services())
    qtbot.addWidget(window)
    assert window.objectName() == "mainWindow"
    assert window.windowTitle() == "Sonar"
    for name in ["newRecordButton", "startButton", "pauseButton", "stopButton", "settingsButton"]:
        find(window, QPushButton, name)
    for name in ["levelMeter", "recordTitleLabel", "recordDateLabel"]:
        find(window, QWidget, name)
    # 상단·하단 안내 문구를 두지 않는다 (#70)
    texts = [label.text() for label in window.findChildren(QLabel)]
    assert not any("하세요" in t or "전사합니다" in t for t in texts)


def test_settings_button_top_right(qtbot):
    window = MainWindow(make_services())
    qtbot.addWidget(window)
    window.resize(1200, 800)
    window.show()
    button = find(window, QPushButton, "settingsButton")
    pos = button.mapTo(window, QPoint(0, 0))
    assert pos.x() > window.width() * 0.6
    assert pos.y() < window.height() * 0.2


def test_monitor_map_click_selects(qtbot):
    services = make_services()
    dialog = SettingsDialog(services.settings, services)
    qtbot.addWidget(dialog)
    dialog.resize(700, 500)
    dialog.show()
    monitor_map = find(dialog, QWidget, "monitorMap")
    rect = monitor_map.monitor_rect("m2")
    qtbot.mouseClick(monitor_map, Qt.LeftButton, pos=rect.center().toPoint())
    assert monitor_map.selected_id == "m2"
    assert "★" in monitor_map.label_for("m1")
    find(dialog, QPushButton, "settingsApplyButton").click()
    assert services.settings.capture_monitor == "m2"


def test_default_inputs(qtbot):
    services = make_services()
    assert services.settings.system_audio is True
    assert services.settings.mic_device is None  # 기본 입력 장치(내장 마이크)
    dialog = SettingsDialog(services.settings, services)
    qtbot.addWidget(dialog)
    assert find(dialog, QCheckBox, "systemAudioCheck").isChecked()
    assert find(dialog, QCheckBox, "openOnPrimaryCheck").isChecked()
    combo = find(dialog, QComboBox, "micCombo")
    assert combo.currentData() is None
    assert "기본" in combo.currentText()


def test_level_meter_gain():
    from lecture_helper.ui.controls import display_level
    assert abs(display_level(0.3) - 0.6) < 1e-9
    assert display_level(0.8) == 1.0
    assert display_level(0.0) == 0.0


def test_settings_persist(qtbot):
    services = make_services()
    dialog = SettingsDialog(services.settings, services)
    qtbot.addWidget(dialog)
    find(dialog, QCheckBox, "systemAudioCheck").setChecked(False)
    combo = find(dialog, QComboBox, "micCombo")
    combo.setCurrentIndex(combo.findData("1"))
    find(dialog, QPushButton, "settingsApplyButton").click()
    again = Settings.load()
    assert again.system_audio is False
    assert again.mic_device == "1"
