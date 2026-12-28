from PySide6.QtWidgets import QComboBox, QPushButton, QTableWidget

from helpers import make_services, read_log, use_fake_ai
from lecture_helper.ai.connections import FEATURES, Choice, Connections
from lecture_helper.ai.jobs import AIJobs
from lecture_helper.settings import Settings


def test_defaults_all_terra_medium():
    connections = Connections(Settings())
    for feature in FEATURES:
        assert connections.assignment(feature) == Choice("codex", None, "medium")


def test_change_one_feature(monkeypatch, tmp_path, qtbot):
    log = use_fake_ai(monkeypatch, tmp_path, responses=["a", "b"])
    settings = Settings()
    connections = Connections(settings)
    connections.set_assignment("questions", Choice("codex", "gpt-6.1-sol", "medium"))
    jobs = AIJobs(connections, threaded=False)
    jobs.submit("questions", "질문", on_done=lambda t: None)
    jobs.submit("live", "기록", on_done=lambda t: None)
    models = [e["args"][e["args"].index("--model") + 1] for e in read_log(log)]
    assert models == ["gpt-6.1-sol", "gpt-6.1-terra"]


def test_answer_records_model(monkeypatch, tmp_path, qtbot):
    use_fake_ai(monkeypatch, tmp_path, responses=["결과"])
    jobs = AIJobs(Connections(Settings()), threaded=False)
    job_id = jobs.submit("live", "기록", on_done=lambda t: None)
    assert jobs.model_for(job_id) == "gpt-6.1-terra"


def test_assignment_table_ui(monkeypatch, tmp_path, qtbot):
    use_fake_ai(monkeypatch, tmp_path)
    from lecture_helper.ui.settings_dialog import SettingsDialog
    services = make_services()
    dialog = SettingsDialog(services.settings, services)
    qtbot.addWidget(dialog)
    table = dialog.findChild(QTableWidget, "assignmentTable")
    names = [table.item(r, 0).text() for r in range(table.rowCount())]
    assert names == ["실시간 기록", "누적 요약", "추천 질문", "AI 대화", "최종 문서", "제목"]
    row = names.index("AI 대화")  # 추천 질문·누적 요약 줄은 실시간 기록을 따른다
    model = table.cellWidget(row, 2)
    assert isinstance(model, QComboBox)
    model.setEditText("gpt-6.1-sol")
    dialog.findChild(QPushButton, "settingsApplyButton").click()
    again = Connections(Settings.load())
    assert again.assignment("chat").model == "gpt-6.1-sol"
    assert again.assignment("live").model is None


def test_new_default_applies_to_untouched_features(monkeypatch, tmp_path, qtbot):
    use_fake_ai(monkeypatch, tmp_path)
    from lecture_helper.ui.settings_dialog import SettingsDialog
    services = make_services()
    dialog = SettingsDialog(services.settings, services)
    qtbot.addWidget(dialog)
    default_model = dialog.findChild(QComboBox, "aiModelCombo")
    default_model.addItem("gpt-6.1-sol", "gpt-6.1-sol")
    default_model.setCurrentIndex(default_model.findData("gpt-6.1-sol"))
    effort = dialog.findChild(QComboBox, "aiEffortCombo")
    effort.setCurrentIndex(effort.findData("high"))
    table = dialog.findChild(QTableWidget, "assignmentTable")
    table.cellWidget(FEATURES.index("chat"), 2).setEditText("gpt-6.2-astra")  # 사용자가 바꾼 줄
    dialog.findChild(QPushButton, "settingsApplyButton").click()
    again = Connections(Settings.load())
    for feature in FEATURES:
        if feature != "chat":
            assert again.assignment(feature) == Choice("codex", "gpt-6.1-sol", "high"), feature
    assert again.assignment("chat").model == "gpt-6.2-astra"


def test_cumulative_and_questions_rows_follow_live(monkeypatch, tmp_path, qtbot):
    use_fake_ai(monkeypatch, tmp_path)
    from lecture_helper.ui.settings_dialog import SettingsDialog
    services = make_services()
    Connections(services.settings).set_assignment("live", Choice("codex", "gpt-6.2-astra", "low"))
    dialog = SettingsDialog(services.settings, services)
    qtbot.addWidget(dialog)
    table = dialog.findChild(QTableWidget, "assignmentTable")
    live = FEATURES.index("live")
    linked = [FEATURES.index("cumulative"), FEATURES.index("questions")]
    for row in linked:  # 실시간 기록과 한 번에 요청하므로 따로 고를 수 없다
        widgets = [table.cellWidget(row, column) for column in (1, 2, 3)]
        assert not any(widget.isEnabled() for widget in widgets)
        assert widgets[1].toolTip() == "실시간 기록과 한 번에 요청합니다(사용량 절약)"
        assert widgets[1].currentText() == "gpt-6.2-astra" and widgets[2].currentData() == "low"
    table.cellWidget(live, 2).setEditText("gpt-6.1-sol")
    table.cellWidget(live, 3).setCurrentIndex(table.cellWidget(live, 3).findData("high"))
    for row in linked:
        assert table.cellWidget(row, 2).currentText() == "gpt-6.1-sol" and table.cellWidget(row, 3).currentData() == "high"
    dialog.findChild(QPushButton, "settingsApplyButton").click()
    saved = Settings.load().ai.get("assignments", {})
    assert saved["live"]["model"] == "gpt-6.1-sol"
    assert "cumulative" not in saved and "questions" not in saved
