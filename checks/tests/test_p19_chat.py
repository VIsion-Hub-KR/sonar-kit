from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QPlainTextEdit, QPushButton, QSplitter, QTabWidget, QTextBrowser, QToolButton

from helpers import make_services, read_log, use_fake_ai
from lecture_helper.features import chat
from lecture_helper.features import questions as qs
from lecture_helper.settings import Settings
from lecture_helper.store import Paragraph, RecordStore


def window(qtbot):
    from lecture_helper.ui.main_window import MainWindow
    w = MainWindow(make_services())
    qtbot.addWidget(w)
    return w


def test_bubbles_left_right(qtbot):
    from lecture_helper.ui.chat_panel import render_html
    html = render_html([chat.ChatMessage("user", "질문입니다"), chat.ChatMessage("assistant", "답입니다")])
    user_at, ai_at = html.index("질문입니다"), html.index("답입니다")
    assert 'align="right"' in html[:user_at] and 'align="left"' in html[user_at:ai_at]


def test_markdown_rendered_and_copy_raw(qtbot):
    from lecture_helper.ui.chat_panel import ChatPanel
    panel = ChatPanel()
    qtbot.addWidget(panel)
    panel.set_messages([chat.ChatMessage("assistant", "**굵게**\n\n- 항목 하나\n- 항목 둘")])
    view = panel.findChild(QTextBrowser, "chatView")
    assert "**" not in view.toPlainText() and "굵게" in view.toPlainText()
    panel.copy_message(0)
    assert QGuiApplication.clipboard().text() == "**굵게**\n\n- 항목 하나\n- 항목 둘"


def test_no_forced_scroll(qtbot):
    from lecture_helper.ui.chat_panel import ChatPanel
    panel = ChatPanel()
    qtbot.addWidget(panel)
    panel.resize(300, 200)
    panel.show()
    panel.set_messages([chat.ChatMessage("assistant", "긴 답 " * 80) for _ in range(6)])
    bar = panel.findChild(QTextBrowser, "chatView").verticalScrollBar()
    bar.setValue(0)
    panel.set_messages(panel.messages + [chat.ChatMessage("assistant", "새 답")])
    assert bar.value() == 0


def test_splitter_ratio_persist_min(qtbot):
    w = window(qtbot)
    w.resize(1200, 800)
    w.show()
    splitter = w.findChild(QSplitter, "mainSplitter")
    assert splitter.widget(0).minimumWidth() == 340 and splitter.widget(1).minimumWidth() == 280
    splitter.setSizes([500, 600])
    w.save_splitter()
    assert Settings.load().ui["splitter"] == splitter.sizes()


def test_prompt_allows_outside_knowledge():
    record = RecordStore().create()
    record.append_paragraph(Paragraph.new(0, 5, "가" * 70000))
    prompt = chat.build_chat_prompt("이 원리를 다른 업무에도 쓸 수 있나요?", record, context="나는 강사다")
    assert "전사에 없는 내용" in prompt and "강의에서 확인한 발언" in prompt
    transcript = prompt.split("<Transcript>")[1].split("</Transcript>")[0]
    assert len(transcript) <= chat.TRANSCRIPT_LIMIT + 200
    assert "나는 강사다" in prompt


def test_ask_flow(monkeypatch, tmp_path, qtbot):
    log = use_fake_ai(monkeypatch, tmp_path, responses=["**답** 입니다"])
    w = window(qtbot)
    w.controller.new_record()
    w.findChild(QPlainTextEdit, "chatInput").setPlainText("자동화 기준이 뭔가요?")
    w.findChild(QPushButton, "chatSendButton").click()
    qtbot.waitUntil(lambda: len(chat.messages_of(w.controller.record)) == 2, timeout=10000)
    messages = chat.messages_of(w.controller.record)
    assert messages[0].role == "user" and messages[1].text == "**답** 입니다"
    assert messages[1].model == "gpt-6.1-terra"
    assert "자동화 기준이 뭔가요?" in read_log(log)[0]["prompt"]
    assert w.findChild(QToolButton, "chatModelButton") is not None


def test_question_send_goes_to_chat(monkeypatch, tmp_path, qtbot):
    use_fake_ai(monkeypatch, tmp_path, responses=["답"])
    w = window(qtbot)
    record = w.controller.new_record()
    record.append_paragraph(Paragraph.new(0, 5, "반복 업무는 자동화 후보입니다"))
    qs.add_questions(record, [{"question": "반복 업무가 아니어도 자동화할 수 있을까요?", "quote": "반복 업무는",
                               "source_ids": [record.paragraphs[0].id]}])
    w.questions_panel.bind(record)
    w.questions_panel.findChild(QPushButton, "questionSendButton").click()
    tabs = w.findChild(QTabWidget, "rightTabs")
    assert tabs.tabText(tabs.currentIndex()) == "AI 대화"
    qtbot.waitUntil(lambda: len(chat.messages_of(record)) == 2, timeout=10000)
    assert chat.messages_of(record)[0].text == "반복 업무가 아니어도 자동화할 수 있을까요?"
