import json
import struct

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QPushButton

from helpers import make_services
from lecture_helper.features import notion_clip as nc

DOC = """## 개요

이 강의는 **자동화**를 다룹니다.

## 주요 학습 포인트

- **반복 업무**: 후보입니다
  - 하위 설명
- [x] 끝낸 일

### 1. 첫 주제

#### 세부

1. 첫 단계

```markdown
## 코드 안 제목
```
"""


def test_html_heading_classes():
    html = nc.to_html(nc.decorate_headings(DOC))
    assert '<h2 class="block-color-yellow_background">🧭 개요</h2>' in html
    assert '<h3 class="block-color-blue_background">' in html and '<h4 class="block-color-gray_background">' in html
    assert "background-color" not in html  # 글자 바탕을 넣지 않는다


def test_emoji_prefix_once():
    once = nc.decorate_headings(DOC)
    assert "## 🧭 개요" in once and "## 💡 주요 학습 포인트" in once
    assert nc.decorate_headings(once) == once
    assert "## 📌 기타" in nc.decorate_headings("## 기타\n")
    assert "## 📝 요약" in nc.decorate_headings("## 요약\n")


def test_code_block_untouched():
    out = nc.decorate_headings(DOC)
    assert "## 코드 안 제목" in out and "📌 코드 안 제목" not in out


def test_notion_blocks_structure():
    nodes = nc.to_notion_nodes(nc.decorate_headings(DOC))
    h2 = nodes[0]
    assert h2["type"] == "sub_header" and h2["format"] == {"block_color": "yellow_background"}
    assert h2["title"] == [["🧭 개요"]]                        # 글자 서식(바탕) 없음
    para = nodes[1]
    assert para["type"] == "text" and ["자동화", [["b"]]] in para["title"]
    bullet = next(n for n in nodes if n["type"] == "bulleted_list")
    assert bullet["children"][0]["type"] == "bulleted_list" and bullet["children"][0]["title"] == [["하위 설명"]]
    todo = next(n for n in nodes if n["type"] == "to_do")
    assert todo["properties"]["checked"] == [["Yes"]]
    assert any(n["type"] == "sub_sub_header" and n["format"]["block_color"] == "blue_background" for n in nodes)
    assert any(n["type"] == "numbered_list" for n in nodes)
    assert any(n["type"] == "code" for n in nodes)


def decode_pickle(data: bytes) -> list[tuple[str, str]]:
    size, count = struct.unpack_from("<II", data, 0)
    assert size == len(data) - 4
    offset, entries = 8, []
    for _ in range(count):
        pair = []
        for _ in range(2):
            (n,) = struct.unpack_from("<I", data, offset)
            offset += 4
            pair.append(data[offset:offset + 2 * n].decode("utf-16-le"))
            offset += 2 * n + (4 - (2 * n) % 4) % 4
        entries.append(tuple(pair))
    return entries


def test_chromium_custom_data_roundtrip():
    data = nc.chromium_custom_data([("text/_notion-blocks-v3-production", "{\"a\":1}"), ("x", "한글")])
    assert decode_pickle(data) == [("text/_notion-blocks-v3-production", "{\"a\":1}"), ("x", "한글")]


def test_notion_clipboard_payload():
    payload = nc.notion_payload(DOC, space_id="space-1", user_id="user-1")
    blocks = json.loads(payload["text/_notion-blocks-v3-production"])
    assert blocks["action"] == "copy" and blocks["wasSelectionFromSnapshot"] is True
    first = blocks["blocks"][0]["blockSubtree"]["block"]
    value = next(iter(first.values()))["value"]
    assert value["space_id"] == "space-1" and value["last_edited_by_id"] == "user-1"
    assert json.loads(payload["text/_notion-page-source-production"])["spaceId"] == "space-1"


def test_copy_button_sets_text_and_html(qtbot, monkeypatch):
    calls = []
    monkeypatch.setattr(nc, "write_native", lambda md, html: calls.append((md, html)) or False)
    from lecture_helper.ui.main_window import MainWindow
    w = MainWindow(make_services())
    qtbot.addWidget(w)
    record = w.controller.new_record()
    record.extra.update(document=DOC, document_state="complete")
    w.show_record(record)
    w.findChild(QPushButton, "copyNotionButton").click()
    mime = QGuiApplication.clipboard().mimeData()
    assert mime.text().startswith("## 🧭 개요") and "block-color-yellow_background" in mime.html()
    assert calls and calls[0][0].startswith("## 🧭 개요")
