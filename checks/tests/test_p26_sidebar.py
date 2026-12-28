import hashlib
import json
import time
from datetime import datetime

from PySide6.QtWidgets import QLineEdit, QListWidget, QPushButton, QWidget

from helpers import make_services
from lecture_helper.clock import format_date
from lecture_helper.settings import Settings
from lecture_helper.store import Paragraph, RecordStore


def digest(folder):
    h = hashlib.sha256()
    for path in sorted(folder.rglob("*")):
        if path.is_file():
            h.update(path.name.encode())
            h.update(path.read_bytes())
    return h.hexdigest()


def make_records(n):
    store, records = RecordStore(), []
    for i in range(n):
        record = store.create()
        record.title = f"기록 {i:02d} {'자동화' if i % 2 else '노션'}"
        record.created_at = time.time() - (n - i) * 60
        record.append_paragraph(Paragraph.new(0, 3, f"{i}번 전사"))
        record.save()
        records.append(record)
    return records


def window(qtbot):
    from lecture_helper.ui.main_window import MainWindow
    w = MainWindow(make_services())
    qtbot.addWidget(w)
    return w


def test_list_and_search(qtbot):
    make_records(4)
    w = window(qtbot)
    sidebar = w.findChild(QWidget, "sidebar")
    sidebar.refresh()
    items = sidebar.findChild(QListWidget, "recordList")
    assert items.count() >= 4 and items.item(0).text().startswith("기록 03")
    sidebar.findChild(QLineEdit, "sidebarSearch").setText("자동화")
    texts = [items.item(i).text() for i in range(items.count()) if not items.item(i).isHidden()]
    assert texts and all("자동화" in t for t in texts)


def test_trash_and_restore(qtbot):
    record = make_records(1)[0]
    before = digest(record.folder)
    store = RecordStore()
    store.trash(record.id)
    assert store.folder_for(record.id) is None and record.id in [s.id for s in store.list_trash()]
    store.restore(record.id)
    restored = store.folder_for(record.id)
    assert restored is not None and digest(restored) == before


def test_delete_button_moves_to_trash(qtbot):
    records = make_records(2)
    w = window(qtbot)
    sidebar = w.findChild(QWidget, "sidebar")
    sidebar.refresh()
    sidebar.select(records[0].id)
    sidebar.findChild(QPushButton, "recordDeleteButton").click()
    assert RecordStore().folder_for(records[0].id) is None
    sidebar.findChild(QPushButton, "trashButton").click()
    trash = sidebar.findChild(QListWidget, "trashList")
    assert any("기록 00" in trash.item(i).text() for i in range(trash.count()))


def test_date_format():
    stamp = datetime(2026, 11, 1, 1, 21).timestamp()
    assert format_date(stamp) == "2026년 11월 1일(일) 01:21"


def test_restore_last_selected(qtbot):
    records = make_records(3)
    w = window(qtbot)
    w.findChild(QWidget, "sidebar").select(records[1].id)
    w.close()
    again = window(qtbot)
    assert again.controller.record is not None and again.controller.record.id == records[1].id
    assert Settings.load().ui["last_record"] == records[1].id


def test_records_with_text_times_still_open(qtbot):
    """앞 번호에서 만든 앱이 시각을 글자로 저장한 기록이 섞여 있어도 창이 열리고 최신순으로 보인다."""
    records = make_records(3)
    stamp = datetime(2026, 11, 1, 1, 21)
    for record, value in ((records[0], stamp.isoformat()), (records[1], "모르는 시각")):
        path = record.folder / "record.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["created_at"] = data["closed_at"] = value
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    settings = Settings.load()
    settings.ui["last_record"] = records[0].id
    settings.save()
    w = window(qtbot)
    items = w.findChild(QWidget, "sidebar").findChild(QListWidget, "recordList")
    texts = [items.item(i).text() for i in range(items.count())]
    assert [t[:5] for t in texts] == ["기록 02", "기록 00", "기록 01"]
    assert format_date(stamp.timestamp()) in texts[1]
    opened = w.controller.record
    assert opened.id == records[0].id and opened.created_at == stamp.timestamp()
    assert all(s.closed for s in RecordStore().list() if s.id != records[2].id)


def test_switch_fast(qtbot, monkeypatch):
    records = make_records(20)
    w = window(qtbot)
    sidebar = w.findChild(QWidget, "sidebar")
    sidebar.refresh()
    saves = []
    monkeypatch.setattr("lecture_helper.store.Record.save", lambda self: saves.append(self.id))
    slow = []
    for record in records:
        start = time.perf_counter()
        sidebar.select(record.id)
        slow.append(time.perf_counter() - start)
    assert max(slow) < 0.2 and saves == []
    assert w.controller.record.id == records[-1].id


def test_open_twice_gives_same_record():
    store = RecordStore()
    record = store.create()
    assert store.open(record.id) is record
    assert store.load_folder(record.folder) is record
    assert store.open(record.id) is store.open(record.id)


def test_reopened_record_keeps_final_document(qtbot, monkeypatch, tmp_path):
    from helpers import use_fake_ai
    use_fake_ai(monkeypatch, tmp_path)
    monkeypatch.setenv("FAKE_AI_SMART", "1")
    first, second = make_records(2)
    w = window(qtbot)
    sidebar = w.findChild(QWidget, "sidebar")
    sidebar.refresh()
    sidebar.select(first.id)
    w.generate_final()  # 녹음을 마친 기록의 최종 문서를 만드는 중
    sidebar.select(second.id)
    sidebar.select(first.id)  # 다시 연다
    qtbot.waitUntil(lambda: RecordStore().open(first.id).extra.get("document_state") == "complete" and not w.jobs.callbacks,
                    timeout=15000)
    w.close()
    saved = RecordStore().open(first.id)
    assert saved.extra["document_state"] == "complete"
    assert saved.extra["document"].startswith("## 개요")


def test_trashed_record_is_not_written_again():
    store = RecordStore()
    record = store.create()
    store.trash(record.id)
    record.append_paragraph(Paragraph.new(0, 1, "늦게 온 전사"))
    record.save()  # 휴지통으로 옮긴 뒤의 저장은 폴더를 다시 만들지 않는다
    assert not record.folder.exists()


def test_trash_open_record_leaves_no_ghost(qtbot, monkeypatch, tmp_path):
    import numpy as np
    from fakes.fake_asr import FakeTranscriber
    from fakes.fake_audio import FakeSource
    from helpers import use_fake_ai
    use_fake_ai(monkeypatch, tmp_path)
    monkeypatch.setenv("FAKE_AI_SMART", "1")
    make_records(1)
    mic = FakeSource("mic", np.zeros(16000 * 5, np.float32))
    from lecture_helper.ui.main_window import MainWindow
    w = MainWindow(make_services(make_sources=lambda s: [mic], make_engine=lambda s: FakeTranscriber(),
                                 make_echo_canceller=lambda s: None))
    qtbot.addWidget(w)
    record = w.controller.new_record()
    record.append_paragraph(Paragraph.new(0, 3, "지울 기록"))
    w.generate_final()  # 최종 문서를 만드는 중이고
    w.controller.start()  # 녹음도 하는 중이다
    mic.push(1.0)
    sidebar = w.findChild(QWidget, "sidebar")
    sidebar.select(record.id)
    sidebar.findChild(QPushButton, "recordDeleteButton").click()
    assert mic.running is False and w.controller.state != "recording"
    qtbot.waitUntil(lambda: not w.jobs.callbacks, timeout=15000)  # 늦게 온 AI 결과까지 받는다
    root = RecordStore().root
    assert not [f.name for f in root.iterdir() if f.name.endswith(record.id[:6].upper())]
    assert record.id in [s.id for s in RecordStore().list_trash()]


def test_trash_and_restore_never_nest_folders():
    record = make_records(1)[0]
    store = RecordStore()
    store.trash(record.id)
    taken = store.root / record.folder.name  # 같은 이름의 폴더가 이미 있다
    taken.mkdir(parents=True)
    store.restore(record.id)
    restored = store.folder_for(record.id)
    assert restored is not None and restored.parent == store.root and restored != taken
    assert not (taken / record.folder.name).exists()
    (store.trash_root / restored.name).mkdir(parents=True)
    store.trash(record.id)
    assert record.id in [s.id for s in store.list_trash()]
    assert not (store.trash_root / restored.name / restored.name).exists()
