import json

from lecture_helper.features import media_cleanup as mc
from lecture_helper.store import Paragraph, RecordStore


def finished_record(state="complete"):
    record = RecordStore().create()
    record.append_paragraph(Paragraph.new(0, 3, "전사"))
    for folder, name in (("frames", "frame-00001.jpg"), ("audio", "mic-00001.wav"), ("recordings", "recording-001.wav"),
                         ("imports", "원본.mp3")):
        (record.folder / folder).mkdir(parents=True, exist_ok=True)
        (record.folder / folder / name).write_bytes(b"x" * 10)
    record.extra.update(document="## 개요\n\n본문\n", document_state=state)
    record.closed_at = 1.0
    record.save()
    (record.folder / "강의 노트.md").write_text("## 개요\n\n본문\n", encoding="utf-8")
    return record


def test_cleanup_only_after_verified_doc():
    record = finished_record()
    result = mc.cleanup_if_complete(record)
    assert result.state == "complete"
    for folder in ("frames", "audio", "recordings", "imports"):
        assert not (record.folder / folder).exists()
    log = json.loads((record.folder / "media-cleanup.json").read_text(encoding="utf-8"))
    assert sorted(log["removed_directories"]) == ["audio", "frames", "imports", "recordings"]


def test_keeps_text_files():
    record = finished_record()
    mc.cleanup_if_complete(record)
    for name in ("record.json", "전사 전체.txt", "강의 노트.md", "transcript-journal.jsonl"):
        assert (record.folder / name).exists(), name


def test_skip_when_recording_or_failed():
    failed = finished_record(state="failed")
    assert mc.cleanup_if_complete(failed).state == "skipped" and (failed.folder / "recordings").exists()
    open_record = finished_record()
    open_record.closed_at = None
    assert mc.cleanup_if_complete(open_record).state == "skipped"
    mismatch = finished_record()
    (mismatch.folder / "강의 노트.md").write_text("다른 내용", encoding="utf-8")
    assert mc.cleanup_if_complete(mismatch).state == "skipped" and (mismatch.folder / "frames").exists()


def test_resume_invalidates_complete(qtbot):
    from fakes.fake_asr import FakeTranscriber
    from fakes.fake_audio import FakeSource
    from helpers import make_services
    from lecture_helper.session import LectureController
    import numpy as np
    record = finished_record()
    services = make_services(make_sources=lambda s: [FakeSource("mic", np.zeros(16000, np.float32))],
                             make_engine=lambda s: FakeTranscriber(), make_echo_canceller=lambda s: None)
    controller = LectureController(services, threaded=False)
    controller.open_record(RecordStore().open(record.id))
    controller.start()
    assert controller.record.extra["document_state"] == "stale"  # 새 녹음을 이전 완료 결과로 지우지 않는다
    assert mc.cleanup_if_complete(controller.record).state == "skipped"
    controller.stop()


def test_startup_sweep():
    done = finished_record()
    keep = finished_record(state="failed")
    results = mc.sweep(RecordStore())
    assert not (done.folder / "frames").exists() and (keep.folder / "frames").exists()
    assert any(r.state == "complete" for r in results)
