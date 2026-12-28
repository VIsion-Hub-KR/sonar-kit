import json

from PySide6.QtWidgets import QPushButton, QWidget

from helpers import make_services, read_log, use_fake_ai
from lecture_helper.ai.connections import Connections
from lecture_helper.ai.jobs import AIJobs
from lecture_helper.features import live_notes as ln
from lecture_helper.features import visual
from lecture_helper.settings import Settings
from lecture_helper.store import Paragraph, RecordStore


def frames(times):
    return [{"id": f"f{i:05d}", "file": f"frames/frame-{i:05d}.jpg", "t": t, "monitor": "m1"}
            for i, t in enumerate(times, start=1)]


def test_frame_selection_limits():
    window = ln.Window("w1", 0, 60, [])
    chosen = visual.select_frames([window], frames([i * 3 for i in range(20)]))
    assert len(chosen["w1"]) == 6
    many = [ln.Window(f"w{i}", i * 60, i * 60 + 60, []) for i in range(3)]
    picked = visual.select_frames(many, frames([i * 3 for i in range(60)]))
    assert sum(len(v) for v in picked.values()) <= 12


def test_static_frame_reused():
    window = ln.Window("w2", 100, 150, [])
    chosen = visual.select_frames([window], frames([10, 200]))
    assert [f["id"] for f in chosen["w2"]] == ["f00001"]  # 구간 전에 찍힌 정지 화면이 계속 보인다


def setup_record(tmp_path, with_frames=True):
    record = RecordStore().create()
    for i in range(6):
        record.append_paragraph(Paragraph.new(i * 10, i * 10 + 10, f"{i}번째 문장입니다"))
    if with_frames:
        (record.folder / "frames").mkdir()
        with open(record.folder / "screen-journal.jsonl", "w", encoding="utf-8") as handle:
            for entry in frames([0, 20, 40]):
                (record.folder / entry["file"]).write_bytes(b"\xff\xd8\xff\x00")
                handle.write(json.dumps(entry) + "\n")
    return record


def response():
    return json.dumps({"windows": [{"id": "w1", "topic": "화면과 함께 보는 자동화 순서",
                                    "bullets": ["업무를 순서대로 적는다", "반복 업무를 찾는다", "판단과 기록을 나눈다"],
                                    "screen_frame_ids": ["f00002"], "screen_facts": ["슬라이드 제목: 자동화 순서"]}],
                       "summary": ["업무를 적는다"], "cumulative_topic_updates": []}, ensure_ascii=False)


def test_images_passed_to_ai(monkeypatch, tmp_path, qtbot):
    log = use_fake_ai(monkeypatch, tmp_path, responses=[response()])
    record = setup_record(tmp_path)
    engine = ln.LiveNotesEngine(AIJobs(Connections(Settings()), threaded=False), lambda: record, Settings())
    engine.update(now=63)
    args = read_log(log)[0]["args"]
    images = [args[i + 1] for i, a in enumerate(args) if a == "--image"]
    assert len(images) == 3 and all(str(record.folder) in p for p in images)
    assert "screen_frames" in read_log(log)[0]["prompt"]
    block = ln.blocks_of(record)[0]
    assert block.frame_ids == ["f00002"] and block.screen_facts == ["슬라이드 제목: 자동화 순서"]


def test_visual_off_no_images(monkeypatch, tmp_path, qtbot):
    log = use_fake_ai(monkeypatch, tmp_path, responses=[response()])
    record = setup_record(tmp_path)
    settings = Settings(visual_summary=False)
    engine = ln.LiveNotesEngine(AIJobs(Connections(settings), threaded=False), lambda: record, settings)
    engine.update(now=63)
    assert "--image" not in read_log(log)[0]["args"]


def test_visual_summary_default_on():
    assert Settings().visual_summary is True


def test_screen_context_popover(qtbot, monkeypatch, tmp_path):
    from lecture_helper.ui.main_window import MainWindow
    window = MainWindow(make_services())
    qtbot.addWidget(window)
    record = setup_record(tmp_path)
    window.controller.open_record(record)
    window.show()
    window.show_screen_context()
    popover = window.findChild(QWidget, "screenContextPopover")
    assert popover is not None and popover.isVisible()
    assert popover.entry_count() == 3
    menu = window.controls.screen_toggle.context_actions()
    assert "화면 문맥 보기" in [a.text() for a in menu]
