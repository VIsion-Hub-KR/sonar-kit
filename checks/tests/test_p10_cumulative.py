import json

from PySide6.QtWidgets import QTabWidget, QTextBrowser

from helpers import make_services, read_log, use_fake_ai
from lecture_helper.ai.connections import Connections
from lecture_helper.ai.jobs import AIJobs
from lecture_helper.features import cumulative as cu
from lecture_helper.features import live_notes as ln
from lecture_helper.settings import Settings
from lecture_helper.store import Paragraph, RecordStore


def test_core_three():
    merged = cu.merge_cumulative(cu.Cumulative(), ["핵심 하나", "핵심 둘", "핵심 셋"], [], {"w1"})
    assert merged.core == ["핵심 하나", "핵심 둘", "핵심 셋"]
    too_long = cu.merge_cumulative(merged, ["가 " * 10 + "끝", "둘", "셋"], [], {"w1"})
    assert too_long.core == merged.core  # 10단어 초과는 받지 않는다
    assert cu.merge_cumulative(merged, ["하나", "둘", "셋", "넷"], [], set()).core == merged.core


def test_topics_accumulate():
    prev = cu.Cumulative(core=[], topics=[cu.Topic("t1", "자동화 후보", ["매주 같은 보고서"], ["w1"])])
    merged = cu.merge_cumulative(prev, [], [{"id": "t1", "title": "자동화 후보", "bullets": ["판단은 사람이 맡는다"],
                                             "window_ids": ["w1", "w2"]},
                                            {"id": "t2", "title": "검증 기준", "bullets": ["기준이 없으면 알 수 없다"],
                                             "window_ids": ["w3"]}], {"w1", "w2", "w3"})
    assert merged.topics[0].bullets == ["매주 같은 보고서", "판단은 사람이 맡는다"]
    assert merged.topics[0].window_ids == ["w1", "w2"]
    assert merged.topics[1].title == "검증 기준"
    unknown = cu.merge_cumulative(merged, [], [{"id": "t3", "title": "x", "bullets": ["y"], "window_ids": ["w9"]}],
                                  {"w1"})
    assert len(unknown.topics) == 2  # 없는 구간을 가리키면 버린다


def test_pending_shown():
    blocks = [ln.LiveBlock("w1", 0, 50, "앞 주제", ["가", "나", "다"]),
              ln.LiveBlock("w2", 50, 100, "아직 안 합친 주제", ["라", "마", "바"])]
    c = cu.Cumulative(core=["핵심"], topics=[cu.Topic("t1", "주제 하나", ["불릿"], ["w1"])])
    md = cu.render_cumulative_markdown(c, cu.pending_blocks(c, blocks))
    assert "## 핵심 요약" in md and "- 핵심" in md
    assert "## 주제별 누적 정리" in md and "- **주제 하나**" in md and "  - 불릿" in md
    assert "## 이어서 누적할 구간" in md and "아직 안 합친 주제" in md and "앞 주제" not in md.split("## 이어서")[1]


def record_with_window():
    record = RecordStore().create()
    for i in range(5):
        record.append_paragraph(Paragraph.new(i * 12, i * 12 + 12, f"{i}번째 문장입니다"))
    return record


def combined(window_id="w1"):
    return json.dumps({"windows": [{"id": window_id, "topic": "자동화 후보를 고르는 기준",
                                    "bullets": ["반복 보고서가 후보다", "판단은 사람이 맡는다", "기록은 시스템이 맡는다"]}],
                       "summary": ["반복 업무부터 찾는다", "판단과 기록을 나눈다", "결과 기준을 정한다"],
                       "cumulative_topic_updates": [{"id": "t1", "title": "자동화 후보", "bullets": ["반복 보고서가 후보다"],
                                                     "window_ids": [window_id]}]}, ensure_ascii=False)


def test_combined_request_updates_cumulative(monkeypatch, tmp_path, qtbot):
    log = use_fake_ai(monkeypatch, tmp_path, responses=[combined()])
    record = record_with_window()
    engine = ln.LiveNotesEngine(AIJobs(Connections(Settings()), threaded=False), lambda: record)
    engine.update(now=63)
    assert len(read_log(log)) == 1  # 한 요청으로 둘 다
    c = cu.cumulative_of(record)
    assert c.core[0] == "반복 업무부터 찾는다" and c.topics[0].window_ids == ["w1"]
    prompt = read_log(log)[0]["prompt"]
    assert "previous_cumulative_topics" in prompt and "cumulative_pending_blocks" in prompt
    assert "누적 요약" in (record.folder / "누적 요약.md").read_text(encoding="utf-8")


def test_ai_error_keeps_transcribing(monkeypatch, tmp_path, qtbot):
    monkeypatch.setattr("lecture_helper.ai.cli.find_command", lambda provider: None)
    record = record_with_window()
    engine = ln.LiveNotesEngine(AIJobs(Connections(Settings()), threaded=False), lambda: record)
    failures = []
    engine.failed.connect(failures.append)
    engine.update(now=63)
    assert failures and ln.blocks_of(record) == []
    record.append_paragraph(Paragraph.new(61, 70, "전사는 계속된다"))
    assert record.paragraphs[-1].text == "전사는 계속된다"
    use_fake_ai(monkeypatch, tmp_path, responses=[combined()])
    engine.update(now=73)
    assert ln.blocks_of(record) and cu.cumulative_of(record).topics


def test_cumulative_tab(qtbot):
    from lecture_helper.ui.main_window import MainWindow
    window = MainWindow(make_services())
    qtbot.addWidget(window)
    tabs = window.findChild(QTabWidget, "contentTabs")
    assert [tabs.tabText(i) for i in range(tabs.count())][:3] == ["실시간 기록", "누적 요약", "전체 전사"]
    assert window.findChild(QTextBrowser, "cumulativeView") is not None


import pytest


@pytest.mark.real
def test_real_codex_cumulative():
    from test_p09_live_notes import lecture_paragraphs
    record = RecordStore().create()
    for p in lecture_paragraphs():
        record.append_paragraph(p)
    engine = ln.LiveNotesEngine(AIJobs(Connections(Settings()), threaded=False), lambda: record)
    engine.update(now=52, closing=True)
    c = cu.cumulative_of(record)
    assert 1 <= len(c.core) <= 3 and c.topics
    print(ln.LiveNotesEngine.cumulative_markdown(record))
