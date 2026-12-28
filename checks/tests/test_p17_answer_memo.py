from PySide6.QtWidgets import QPlainTextEdit

from lecture_helper.features import questions as qs
from lecture_helper.store import Paragraph, RecordStore
from lecture_helper.ui.questions_panel import QuestionsPanel


def make(qtbot, context_key=""):
    record = RecordStore().create()
    record.append_paragraph(Paragraph.new(0, 5, "반복 업무는 자동화 후보입니다"))
    qs.add_questions(record, [{"question": "반복 업무가 아니어도 자동화할 가치가 있을까요?", "quote": "반복 업무는",
                               "source_ids": [record.paragraphs[0].id], "context_key": context_key}])
    record.save()
    panel = QuestionsPanel()
    qtbot.addWidget(panel)
    panel.bind(record)
    return record, panel


def test_memo_autosave(qtbot):
    record, panel = make(qtbot)
    memo = panel.findChild(QPlainTextEdit, "answerMemoEdit")
    memo.setPlainText("강사 답: 빈도보다 실수 비용이 크면 자동화한다\n둘째 줄")
    qtbot.wait(1300)
    again = RecordStore().open(record.id)
    assert qs.questions_of(again)[0].answer_memo.startswith("강사 답: 빈도보다")


def test_memo_flush_on_switch(qtbot):
    record, panel = make(qtbot)
    panel.findChild(QPlainTextEdit, "answerMemoEdit").setPlainText("바로 저장")
    panel.flush()
    assert qs.questions_of(RecordStore().open(record.id))[0].answer_memo == "바로 저장"


def test_memo_keeps_question(qtbot):
    record, panel = make(qtbot, context_key="old")
    qs.update_question(record, 1, answer_memo="메모가 있다")
    panel.context_key = "new"
    panel.bind(record)
    assert panel.shown_numbers() == [1]


def test_memo_does_not_send(qtbot):
    record, panel = make(qtbot)
    asked = []
    panel.ask.connect(asked.append)
    panel.findChild(QPlainTextEdit, "answerMemoEdit").setPlainText("메모만")
    qtbot.wait(1300)
    assert asked == [] and qs.questions_of(record)[0].done is False
