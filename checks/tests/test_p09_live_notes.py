import json

from PySide6.QtWidgets import QTabWidget, QTextBrowser

from helpers import make_services, read_log, use_fake_ai
from lecture_helper.ai.connections import Connections
from lecture_helper.ai.jobs import AIJobs
from lecture_helper.features import live_notes as ln
from lecture_helper.settings import Settings
from lecture_helper.store import Paragraph, RecordStore


def paragraphs(times):
    return [Paragraph.new(s, e, f"{i}번째 문장입니다") for i, (s, e) in enumerate(times)]


def test_window_40_to_60s():
    ps = paragraphs([(0, 10), (10, 22), (22, 35), (35, 45), (45, 58), (58, 70), (70, 85), (85, 100),
                     (100, 115), (115, 130)])
    first = ln.next_window(ps, done_until=0, now=131, closing=False)
    assert first is not None and 40 <= first.end - first.start <= 60
    second = ln.next_window(ps, done_until=first.end, now=131, closing=False)
    assert second is not None and 40 <= second.end - second.start <= 60 and second.start >= first.end
    rest = ln.next_window(ps, done_until=second.end, now=131, closing=False)
    assert rest is None  # 아직 40초가 안 됐다
    tail = ln.next_window(ps, done_until=second.end, now=131, closing=True)
    assert tail is not None  # 종료·일시정지 꼬리는 짧은 구간으로


def test_long_silence_closes_short_window():
    ps = paragraphs([(0, 10), (10, 20)])
    assert ln.next_window(ps, 0, now=25, closing=False) is None
    assert ln.next_window(ps, 0, now=51, closing=False) is not None  # 30초 넘는 무음


def test_block_markdown_format():
    block = ln.LiveBlock(id="w1", start=91, end=139, topic="이벤트 밀도로 달라진 도시 관찰",
                         bullets=["첫째 요약입니다", "둘째 요약입니다", "셋째 요약입니다"])
    md = ln.render_live_markdown([block], [])
    lines = md.splitlines()
    assert lines[0] == "- **이벤트 밀도로 달라진 도시 관찰(01:31 ~ 02:19)**"
    assert lines[1:4] == ["  - 첫째 요약입니다", "  - 둘째 요약입니다", "  - 셋째 요약입니다"]


def test_pending_transcript_shown_below():
    md = ln.render_live_markdown([], paragraphs([(0, 5)]))
    assert "0번째 문장입니다" in md


def test_validate_rejects_relay_label_table_long():
    ok = ln.LiveBlock("w1", 0, 50, "주제", ["하나 " * 19 + "끝", "둘", "셋"])
    assert ln.validate_block(ok) == []
    long = ln.LiveBlock("w1", 0, 50, "주제", ["하나 " * 20 + "끝", "둘", "셋"])
    relay = ln.LiveBlock("w1", 0, 50, "주제", ["기둥을 없애면 하중이 이동한다고 설명한다", "둘", "셋"])
    label = ln.LiveBlock("w1", 0, 50, "주제", ["(강의 주장) 자동화가 답이다", "둘", "셋"])
    table = ln.LiveBlock("w1", 0, 50, "주제", ["| 항목 | 값 |", "둘", "셋"])
    four = ln.LiveBlock("w1", 0, 50, "주제", ["하나", "둘", "셋", "넷"])
    for bad in (long, relay, label, table, four):
        assert ln.validate_block(bad), bad


def good_response(window_ids):
    return json.dumps({"windows": [{"id": w, "topic": "반복 업무를 자동화 후보로 고르는 기준",
                                    "bullets": ["매주 같은 보고서는 자동화 후보다", "사람이 판단할 부분을 먼저 나눈다",
                                                "기록과 정리는 시스템이 맡는다"], "skipped": False}
                                   for w in window_ids]}, ensure_ascii=False)


def engine_with(monkeypatch, tmp_path, responses):
    log = use_fake_ai(monkeypatch, tmp_path, responses=responses)
    record = RecordStore().create()
    for p in paragraphs([(0, 12), (12, 25), (25, 38), (38, 50), (50, 62)]):
        record.append_paragraph(p)
    jobs = AIJobs(Connections(Settings()), threaded=False)
    engine = ln.LiveNotesEngine(jobs, lambda: record)
    return engine, record, log


def test_engine_requests_ready_window(monkeypatch, tmp_path, qtbot):
    engine, record, log = engine_with(monkeypatch, tmp_path, [good_response(["w1"])])
    engine.update(now=63, closing=False)
    blocks = ln.blocks_of(record)
    assert len(blocks) == 1 and blocks[0].topic.startswith("반복 업무")
    assert 40 <= blocks[0].end - blocks[0].start <= 60
    saved = json.loads((record.folder / "record.json").read_text(encoding="utf-8"))
    assert saved["live_blocks"][0]["bullets"][0] == "매주 같은 보고서는 자동화 후보다"
    assert "실시간 기록" in (record.folder / "실시간 기록.md").read_text(encoding="utf-8")


def test_invalid_retried_once(monkeypatch, tmp_path, qtbot):
    bad = json.dumps({"windows": [{"id": "w1", "topic": "주제", "bullets": ["업무를 나눈다고 설명한다", "둘", "셋"]}]},
                     ensure_ascii=False)
    engine, record, log = engine_with(monkeypatch, tmp_path, [bad, good_response(["w1"])])
    engine.update(now=63, closing=False)
    requests = read_log(log)
    assert len(requests) == 2 and "위반" in requests[1]["prompt"]
    assert ln.blocks_of(record)[0].bullets[0] == "매주 같은 보고서는 자동화 후보다"


def test_invalid_twice_saved_with_warning(monkeypatch, tmp_path, qtbot):
    bad = json.dumps({"windows": [{"id": "w1", "topic": "주제", "bullets": ["업무를 나눈다고 설명한다", "둘", "셋"]}]},
                     ensure_ascii=False)
    engine, record, log = engine_with(monkeypatch, tmp_path, [bad, bad])
    engine.update(now=63, closing=False)
    block = ln.blocks_of(record)[0]
    assert block.warning and len(read_log(log)) == 2


def test_processed_window_not_rewritten(monkeypatch, tmp_path, qtbot):
    engine, record, log = engine_with(monkeypatch, tmp_path, [good_response(["w1"]), good_response(["w2"])])
    engine.update(now=63, closing=False)
    first = ln.blocks_of(record)[0]
    for p in paragraphs([(62, 75), (75, 88), (88, 101), (101, 112)]):
        record.append_paragraph(p)
    engine.update(now=113, closing=False)
    blocks = ln.blocks_of(record)
    assert blocks[0] == first and len(blocks) == 2 and blocks[1].start >= first.end


def test_prompt_includes_method_and_context():
    ps = paragraphs([(0, 30), (30, 60), (60, 100), (100, 150), (150, 200), (200, 250)])
    record_blocks = [ln.LiveBlock("w1", 0, 60, "앞 주제", ["가", "나", "다"]),
                     ln.LiveBlock("w2", 60, 150, "다음 주제", ["라", "마", "바"])]
    window = ln.Window(id="w3", start=200, end=250, paragraphs=[ps[5]])
    prompt = ln.build_block_prompt([window], ps, record_blocks)
    assert "중계 문구" in prompt and "20단어" in prompt
    payload = json.loads(prompt.split("입력:\n", 1)[1])
    item = payload["windows"][0]
    assert len(item["preceding_context"]) <= 3 and all(len(c["text"]) <= 800 for c in item["preceding_context"])
    assert len(item["prior_notes"]) <= 2
    assert all(c["start"] >= 200 - 180 for c in item["preceding_context"])


def test_live_tab_first_and_spacing(qtbot):
    from lecture_helper.ui.main_window import MainWindow
    window = MainWindow(make_services())
    qtbot.addWidget(window)
    tabs = window.findChild(QTabWidget, "contentTabs")
    assert tabs.tabText(0) == "실시간 기록"
    view = window.findChild(QTextBrowser, "liveNotesView")
    view.set_markdown(ln.render_live_markdown([ln.LiveBlock("w1", 0, 50, "주제 하나", ["가", "나", "다"]),
                                               ln.LiveBlock("w2", 50, 100, "주제 둘", ["라", "마", "바"])], []))
    tops = [b.blockFormat().topMargin() for b in view.blocks() if "주제" in b.text()]
    assert len(tops) == 2 and tops[1] >= 1.5 * view.BASE_SPACING


import pytest

from conftest import FIXTURES


def lecture_paragraphs():
    sentences = [s.strip() + "." for s in (FIXTURES / "lecture-51s.txt").read_text(encoding="utf-8").split(".") if s.strip()]
    step = 51.0 / len(sentences)
    return [Paragraph.new(i * step, (i + 1) * step, s) for i, s in enumerate(sentences)]


@pytest.mark.real
def test_real_codex_live_block():
    record = RecordStore().create()
    for p in lecture_paragraphs():
        record.append_paragraph(p)
    engine = ln.LiveNotesEngine(AIJobs(Connections(Settings()), threaded=False), lambda: record)
    engine.update(now=52, closing=True)
    blocks = ln.blocks_of(record)
    assert blocks and not blocks[0].skipped
    assert blocks[0].warning is None, blocks[0].warning
    print(ln.render_live_markdown(blocks, []))


def test_malformed_reply_keeps_live_notes_running(monkeypatch, tmp_path, qtbot):
    bad = json.dumps({"windows": ["x"]})  # JSON이지만 모양이 틀린 답
    engine, record, log = engine_with(monkeypatch, tmp_path, [bad, good_response(["w1"]), good_response(["w2"])])
    engine.update(now=63, closing=False)
    assert engine.busy is False
    assert len(read_log(log)) == 2 and "위반" in read_log(log)[1]["prompt"]  # 잘못된 JSON처럼 한 번 다시 요청
    for p in paragraphs([(62, 75), (75, 88), (88, 101), (101, 112)]):
        record.append_paragraph(p)
    engine.update(now=113, closing=False)  # 다음 구간도 그대로 처리된다
    blocks = ln.blocks_of(record)
    assert [b.id for b in blocks] == ["w1", "w2"] and all(b.topic.startswith("반복 업무") for b in blocks)


def test_save_error_keeps_live_notes_running(monkeypatch, tmp_path, qtbot):
    engine, record, log = engine_with(monkeypatch, tmp_path, [good_response(["w1"]), good_response(["w2"])])
    failures = []
    engine.failed.connect(failures.append)
    real_save = record.save
    calls = []

    def flaky_save():
        calls.append(1)
        if len(calls) == 1:
            raise OSError("디스크가 가득 찼습니다")
        real_save()

    monkeypatch.setattr(record, "save", flaky_save)
    engine.update(now=63, closing=False)
    assert engine.busy is False and "디스크가 가득 찼습니다" in failures[0]
    for p in paragraphs([(62, 75), (75, 88), (88, 101), (101, 112)]):
        record.append_paragraph(p)
    engine.update(now=113, closing=False)
    assert len(read_log(log)) == 2
    assert [b.id for b in ln.blocks_of(record)] == ["w1", "w2"]
