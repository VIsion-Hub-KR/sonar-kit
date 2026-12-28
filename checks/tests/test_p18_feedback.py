import json

from PySide6.QtWidgets import QLabel, QLineEdit, QPushButton, QRadioButton, QWidget

from helpers import read_log, use_fake_ai
from lecture_helper.ai.connections import Connections
from lecture_helper.ai.jobs import AIJobs
from lecture_helper.features import feedback as fb
from lecture_helper.features import live_notes as ln
from lecture_helper.features import questions as qs
from lecture_helper.settings import Settings
from lecture_helper.store import Paragraph, RecordStore
from lecture_helper.ui.questions_panel import QuestionsPanel


def record_with_questions(n=2):
    record = RecordStore().create()
    record.append_paragraph(Paragraph.new(0, 5, "반복 업무는 자동화 후보입니다"))
    qs.add_questions(record, [{"question": f"질문 {i}번은 어떤 조건에서 성립할까요?", "quote": "반복 업무는",
                               "source_ids": [record.paragraphs[0].id]} for i in range(n)])
    record.save()
    return record


def test_rating_saved_across_records(qtbot):
    record = record_with_questions()
    panel = QuestionsPanel()
    qtbot.addWidget(panel)
    panel.bind(record)
    panel.cards[0].findChild(QPushButton, "rateGoodButton").click()   # 2번
    panel.cards[1].findChild(QPushButton, "rateBadButton").click()    # 1번
    entries = fb.FeedbackStore().entries()
    assert [(e.question, e.rating) for e in entries] == [("질문 1번은 어떤 조건에서 성립할까요?", "good"),
                                                       ("질문 0번은 어떤 조건에서 성립할까요?", "bad")]
    assert qs.questions_of(RecordStore().open(record.id))[1].rating == "good"
    other = RecordStore().create()
    assert fb.prompt_section()["good"] == ["질문 1번은 어떤 조건에서 성립할까요?"]


def test_next_prompt_includes_examples(monkeypatch, tmp_path, qtbot):
    store = fb.FeedbackStore()
    for i in range(7):
        store.add(f"좋은 질문 {i}", "good")
        store.add(f"별로 질문 {i}", "bad", reason="단답형")
    section = fb.prompt_section()
    assert section["good"][0] == "좋은 질문 6" and len(section["good"]) == 5
    assert section["bad"][0] == {"question": "별로 질문 6", "reason": "단답형"} and len(section["bad"]) == 5
    record = RecordStore().create()
    for i in range(5):
        record.append_paragraph(Paragraph.new(i * 12, i * 12 + 12, f"{i}번째 문장입니다"))
    log = use_fake_ai(monkeypatch, tmp_path, responses=['{"windows": []}'])
    ln.LiveNotesEngine(AIJobs(Connections(Settings()), threaded=False), lambda: record, Settings()).update(now=63)
    prompt = read_log(log)[0]["prompt"]
    payload = json.loads(prompt.split("입력:\n", 1)[1])
    assert payload["question_feedback"]["good"][0] == "좋은 질문 6"
    assert "question_feedback" in prompt.split("입력:")[0]


def test_manual_feedback(qtbot):
    panel = QuestionsPanel()
    qtbot.addWidget(panel)
    panel.findChild(QPushButton, "manualFeedbackButton").click()
    dialog = panel.findChild(QWidget, "manualFeedbackDialog")
    dialog.findChild(QLineEdit, "manualQuestionInput").setText("직접 넣은 좋은 질문 예시입니다")
    dialog.findChild(QRadioButton, "manualGoodRadio").setChecked(True)
    dialog.findChild(QPushButton, "manualSaveButton").click()
    entry = fb.FeedbackStore().entries()[-1]
    assert entry.question == "직접 넣은 좋은 질문 예시입니다" and entry.source == "manual" and entry.rating == "good"


def test_feedback_count_label(qtbot):
    store = fb.FeedbackStore()
    store.add("가", "good")
    store.add("나", "bad")
    panel = QuestionsPanel()
    qtbot.addWidget(panel)
    panel.refresh_feedback()
    assert panel.findChild(QLabel, "feedbackCountLabel").text() == "평가 반영: 좋음 1 · 별로 1"
