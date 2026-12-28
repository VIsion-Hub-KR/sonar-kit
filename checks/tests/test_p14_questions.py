import json

from PySide6.QtWidgets import QCheckBox, QPushButton, QTabWidget, QWidget

from helpers import make_services, use_fake_ai
from lecture_helper.ai.connections import Connections
from lecture_helper.ai.jobs import AIJobs
from lecture_helper.features import live_notes as ln
from lecture_helper.features import questions as qs
from lecture_helper.settings import Settings
from lecture_helper.store import Paragraph, RecordStore


def record_with_paragraphs():
    record = RecordStore().create()
    for i in range(5):
        record.append_paragraph(Paragraph.new(i * 12, i * 12 + 12, f"반복 업무는 자동화 후보입니다 {i}"))
    return record


def items(n, start=0):
    return [{"question": f"이 기준은 작은 팀에도 그대로 맞을까요 {start + i}?", "quote": "반복 업무는 자동화 후보입니다 0",
             "source_ids": []} for i in range(n)]


def test_numbering_fixed_desc(qtbot):
    record = record_with_paragraphs()
    pid = record.paragraphs[0].id
    added = qs.add_questions(record, [dict(i, source_ids=[pid]) for i in items(3)])
    assert [q.number for q in added] == [1, 2, 3]
    qs.add_questions(record, [dict(i, source_ids=[pid]) for i in items(1, 3)])
    assert [q.number for q in qs.questions_of(record)] == [1, 2, 3, 4]
    from lecture_helper.ui.questions_panel import QuestionsPanel
    panel = QuestionsPanel()
    qtbot.addWidget(panel)
    panel.set_questions(qs.questions_of(record))
    assert panel.shown_numbers() == [4, 3, 2, 1]


def test_checkbox_persist(qtbot):
    record = record_with_paragraphs()
    qs.add_questions(record, [dict(i, source_ids=[record.paragraphs[0].id]) for i in items(2)])
    from lecture_helper.ui.questions_panel import QuestionsPanel
    panel = QuestionsPanel()
    qtbot.addWidget(panel)
    panel.changed.connect(lambda: (record.save()))
    panel.bind(record)
    checks = panel.findChildren(QCheckBox, "questionCheck")
    checks[-1].setChecked(True)  # 화면 아래쪽 = 1번
    again = RecordStore().open(record.id)
    assert [q.done for q in qs.questions_of(again)] == [True, False]


def test_send_auto_checks(qtbot):
    record = record_with_paragraphs()
    qs.add_questions(record, [dict(i, source_ids=[record.paragraphs[0].id]) for i in items(1)])
    from lecture_helper.ui.questions_panel import QuestionsPanel
    panel = QuestionsPanel()
    qtbot.addWidget(panel)
    panel.bind(record)
    asked = []
    panel.ask.connect(asked.append)
    panel.findChild(QPushButton, "questionSendButton").click()
    assert asked and asked[0].number == 1
    assert qs.questions_of(record)[0].done is True


def test_questions_from_combined_request(monkeypatch, tmp_path, qtbot):
    record = record_with_paragraphs()
    response = json.dumps({"windows": [{"id": "w1", "topic": "자동화 후보 고르기",
                                        "bullets": ["반복 업무가 후보다", "판단은 사람이 한다", "기록은 시스템이 한다"]}],
                           "summary": [], "cumulative_topic_updates": [],
                           "questions": [{"question": "반복 횟수만으로 자동화 후보를 정해도 될까요?",
                                          "quote": "반복 업무는 자동화 후보입니다 0",
                                          "source_ids": [record.paragraphs[0].id], "reason": "빈도 외 기준",
                                          "score": 5}]}, ensure_ascii=False)
    use_fake_ai(monkeypatch, tmp_path, responses=[response])
    engine = ln.LiveNotesEngine(AIJobs(Connections(Settings()), threaded=False), lambda: record)
    engine.update(now=63)
    questions = qs.questions_of(record)
    assert [q.number for q in questions] == [1] and questions[0].text.startswith("반복 횟수만으로")


def test_right_tabs_names(qtbot):
    from lecture_helper.ui.main_window import MainWindow
    window = MainWindow(make_services())
    qtbot.addWidget(window)
    tabs = window.findChild(QTabWidget, "rightTabs")
    assert [tabs.tabText(i) for i in range(tabs.count())] == ["추천 질문", "AI 대화"]
    assert window.findChild(QWidget, "questionsPanel") is not None
