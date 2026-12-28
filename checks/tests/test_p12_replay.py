import json

from helpers import read_log, use_fake_ai
from lecture_helper.ai.connections import Connections
from lecture_helper.ai.jobs import AIJobs
from lecture_helper.features import live_notes as ln
from lecture_helper.features import replay
from lecture_helper.settings import Settings
from lecture_helper.store import Paragraph, RecordStore

SENTENCES = ["먼저 지금 하고 있는 일을 순서대로 적어 봅니다", "누가 어떤 자료를 받아서 무엇을 하는지 적습니다",
             "그다음 반복되는 일을 찾습니다", "매주 같은 보고서를 만든다면 그 일이 자동화 후보입니다"]


def block_json(window_id, topic="업무 순서를 적고 반복 업무를 찾는다"):
    return json.dumps({"windows": [{"id": window_id, "topic": topic,
                                    "bullets": ["업무를 순서대로 적는다", "반복 업무를 찾는다", "보고서는 자동화 후보다"]}],
                       "summary": [], "cumulative_topic_updates": []}, ensure_ascii=False)


def make_record(second_texts):
    record = RecordStore().create()
    for i, text in enumerate(SENTENCES):
        record.append_paragraph(Paragraph.new(i * 12, i * 12 + 12, text))
    record.append_paragraph(Paragraph.new(48, 58, "여기까지가 첫 번째 단계입니다"))
    for i, text in enumerate(second_texts):
        record.append_paragraph(Paragraph.new(61 + i * 12, 73 + i * 12, text))
    record.append_paragraph(Paragraph.new(121, 125, "다음으로 넘어갑니다"))
    return record


def test_replayed_text_skipped(monkeypatch, tmp_path, qtbot):
    log = use_fake_ai(monkeypatch, tmp_path, responses=[block_json("w1")])
    record = make_record(SENTENCES)  # 되감아서 같은 내용을 다시 듣는다
    engine = ln.LiveNotesEngine(AIJobs(Connections(Settings()), threaded=False), lambda: record)
    engine.update(now=130)
    blocks = ln.blocks_of(record)
    assert blocks[1].skipped and blocks[1].id == "w2"
    md = engine.markdown(record)
    assert "다시 듣" not in md and "앞서 정리" not in md
    assert sum(line.startswith("- **") for line in md.splitlines()) == 1  # 정리된 주제 하나만 보인다
    assert len(read_log(log)) == 1


def test_similar_but_new_not_skipped(monkeypatch, tmp_path, qtbot):
    new = ["먼저 지금 하고 있는 일을 순서대로 적고 걸린 시간을 분 단위로 잽니다",
           "보고서 세 개 중 두 개는 이미 자동화했습니다", "남은 하나는 판단이 많아 사람이 맡습니다",
           "이 결과로 주 다섯 시간을 줄였습니다"]
    log = use_fake_ai(monkeypatch, tmp_path, responses=[block_json("w1"), block_json("w2", "자동화 결과와 남은 판단 업무")])
    record = make_record(new)
    engine = ln.LiveNotesEngine(AIJobs(Connections(Settings()), threaded=False), lambda: record)
    engine.update(now=130)
    blocks = ln.blocks_of(record)
    assert len(blocks) == 2 and not blocks[1].skipped
    prompts = [entry["prompt"] for entry in read_log(log)]
    assert any("repeat_candidates" in p for p in prompts)


def test_similarity_measure():
    assert replay.similarity("같은 문장을 다시 듣는다", "같은 문장을 다시 듣는다") == 1.0
    assert replay.similarity("완전히 다른 내용", "자동화 후보를 찾는 법") < 0.3


def test_placeholder_text_rejected():
    block = ln.LiveBlock("w2", 0, 50, "앞서 정리한 내용 다시 듣는 중", ["가", "나", "다"])
    assert ln.validate_block(block)
