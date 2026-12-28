import json

from PySide6.QtWidgets import QCheckBox, QLabel

from helpers import read_log, use_fake_ai
from lecture_helper.ai.connections import Connections
from lecture_helper.ai.jobs import AIJobs
from lecture_helper.features import live_notes as ln
from lecture_helper.features import questions as qs
from lecture_helper.settings import Settings
from lecture_helper.store import Paragraph, RecordStore


def make_record(n=5):
    record = RecordStore().create()
    for i in range(n):
        record.append_paragraph(Paragraph.new(i * 12, i * 12 + 12, f"매주 같은 보고서를 만든다면 그 일이 자동화 후보입니다 {i}"))
    return record


def ask(record, text, quote="매주 같은 보고서를 만든다면", score=5):
    return {"question": text, "quote": quote, "source_ids": [record.paragraphs[0].id], "reason": "빈틈", "score": score}


def run(monkeypatch, tmp_path, record, questions):
    response = json.dumps({"windows": [{"id": "w1", "topic": "자동화 후보 고르기", "bullets": ["가", "나", "다"]}],
                           "summary": [], "cumulative_topic_updates": [], "questions": questions}, ensure_ascii=False)
    log = use_fake_ai(monkeypatch, tmp_path, responses=[response])
    engine = ln.LiveNotesEngine(AIJobs(Connections(Settings()), threaded=False), lambda: record)
    engine.update(now=63)
    return log


def test_zero_to_three(monkeypatch, tmp_path, qtbot):
    record = make_record()
    run(monkeypatch, tmp_path, record, [ask(record, f"보고서가 매주 바뀌면 자동화 기준은 어떻게 달라질까요 {i}?", score=4 + (i % 2))
                                        for i in range(5)])
    assert len(qs.questions_of(record)) == 3
    assert all(q.score == 5 for q in qs.questions_of(record)[:2])


def test_zero_questions_allowed(monkeypatch, tmp_path, qtbot):
    record = make_record()
    run(monkeypatch, tmp_path, record, [])
    assert qs.questions_of(record) == []


def test_requires_evidence(monkeypatch, tmp_path, qtbot):
    record = make_record()
    run(monkeypatch, tmp_path, record, [ask(record, "강의에 없는 말을 근거로 한 질문은 버려질까요?", quote="강의에 없는 문장"),
                                        ask(record, "점수가 낮은 질문도 남을까요 그렇다면 왜일까요?", score=3)])
    assert qs.questions_of(record) == []


def test_display_question_above_quote(qtbot):
    from lecture_helper.ui.questions_panel import QuestionsPanel
    record = make_record()
    qs.add_questions(record, [ask(record, "보고서 형식이 자주 바뀌면 자동화 효과가 남을까요?")])
    panel = QuestionsPanel()
    qtbot.addWidget(panel)
    panel.bind(record)
    card = panel.cards[0]
    order = [card.body.itemAt(i) for i in range(card.body.count())]
    widgets = []
    for item in order:
        if item.layout():
            widgets += [item.layout().itemAt(j).widget() for j in range(item.layout().count())]
        elif item.widget():
            widgets.append(item.widget())
    names = [w.objectName() for w in widgets if w is not None]
    assert names.index("questionText") < names.index("questionQuote")
    quote = card.findChild(QLabel, "questionQuote").text()
    assert "강의에서 나온 말" in quote and "매주 같은 보고서" in quote
    labels = " ".join(label.text() for label in card.findChildren(QLabel))
    for kind in ("반례 탐색", "근거 점검", "전제 검토"):
        assert kind not in labels


def test_previous_hidden_by_default(qtbot):
    from lecture_helper.ui.questions_panel import QuestionsPanel
    record = make_record()
    qs.add_questions(record, [dict(ask(record, "예전 맥락으로 만든 질문은 기본으로 숨겨질까요?"), context_key="old"),
                              dict(ask(record, "지금 맥락으로 만든 질문은 기본으로 보일까요?"), context_key="now")])
    panel = QuestionsPanel()
    qtbot.addWidget(panel)
    panel.context_key = "now"
    panel.bind(record)
    assert panel.shown_numbers() == [2]
    panel.findChild(QCheckBox, "showPreviousQuestionsCheck").setChecked(True)
    assert panel.shown_numbers() == [2, 1]


def test_prompt_rules_and_references(monkeypatch, tmp_path, qtbot):
    record = make_record(30)
    log = run(monkeypatch, tmp_path, record, [])
    prompt = read_log(log)[0]["prompt"]
    assert "중학생도 이해할 수 있게" in prompt and "빈틈" in prompt and "단답" in prompt
    payload = json.loads(prompt.split("입력:\n", 1)[1])
    refs = payload["question_references"]
    assert len(refs) <= 20 and all(len(r["text"]) <= 600 for r in refs)


import pytest


@pytest.mark.real
def test_real_codex_questions():
    from test_p09_live_notes import lecture_paragraphs
    record = RecordStore().create()
    for p in lecture_paragraphs():
        record.append_paragraph(p)
    engine = ln.LiveNotesEngine(AIJobs(Connections(Settings()), threaded=False), lambda: record, Settings())
    engine.update(now=52, closing=True)
    for q in qs.questions_of(record):
        print(q.number, q.score, q.text, "| 근거:", q.quote)
    assert len(qs.questions_of(record)) <= 3
