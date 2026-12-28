# P25 Notion 붙여넣기 서식

## 목표

- 최종 문서의 H2는 노란 배경, H3는 파란 배경, H4는 회색 배경으로 보입니다.
- H2 앞에 이모지가 한 번 붙습니다(개요 🧭, 주요 학습 포인트 💡, 요약 📝, 그 밖 📌).
- [Notion으로 복사]를 누르고 Notion에 붙이면 같은 블록 배경이 들어갑니다. 글자 바탕은 칠하지 않습니다.

## Codex가 할 일

1. `SPEC.md`의 "P25 Notion 붙여넣기 서식"을 읽습니다.
2. `checks/stages.json`의 `"P25"` 목록에서 새 테스트 `test_p25_clipboard.py`를 읽습니다. `conftest.py`, `helpers.py`, `fakes/`도 읽습니다.
   - `test_p08_ai.py`에 더해진 `test_cancelled_worker_does_not_emit`도 읽습니다.
   - `conftest.py`는 테스트마다 클립보드를 지웁니다. 이 파일은 고치지 않습니다.
3. `features/notion_clip.py`를 만듭니다.
   - `decorate_headings`: 코드 칸 밖의 H2에만 이모지를 한 번 붙입니다.
   - `to_html`: H2~H4에 `block-color-…` 클래스. 글자 바탕 스타일은 넣지 않습니다.
   - `to_notion_nodes`, `notion_payload`: Notion 앱끼리 복사할 때 쓰는 블록 형식.
   - `chromium_custom_data`: 그 블록 형식을 클립보드용 바이트로 묶습니다.
   - `write_native`, `copy_document`: Notion 앱이 있으면 블록 형식까지, 없으면 글과 HTML만 넣습니다.
4. `MarkdownView`에 `heading_colors`를 더합니다. 최종 문서 보기만 켭니다.
5. 최종 문서 탭에 `copyNotionButton`("Notion으로 복사")을 둡니다.
6. `AIJobs._emit`: 취소된 작업은 신호를 보내지 않습니다.
7. 확인을 통과하면 수강생에게 안내합니다: 앞에 열어 둔 앱 창을 닫고 `앱열기.command`(Mac)·`앱열기.bat`(Windows)을 더블클릭합니다.

## 확인 방법

- Codex가 키트 폴더에서 실행합니다.
  ```
  uv run --no-project --python 3.12 checks/run_check.py P25
  uv run --no-project --python 3.12 checks/run_check.py real P25
  ```
  - 단원 끝 실제 확인입니다: 실제 Codex 최종 문서와 제목. 실행 전에 한 줄로 알립니다. 1~3분 걸립니다.
- 수강생이 볼 것
  - "최종 문서" 탭의 H2·H3·H4가 노랑·파랑·회색 배경입니다. H2 앞에 이모지가 있습니다.
  - [Notion으로 복사]를 누르고 Notion 페이지에 Cmd+V로 붙입니다.
  - Notion에서도 제목 블록 배경이 같은 색입니다. 노란 배경 안에 노란 글자 바탕이 겹치지 않습니다.

## 끝나는 조건

- 마지막 줄이 `CHECK_OK P25`입니다.
- 실제 확인은 `CHECK_OK real P25`입니다. Codex 로그인 문제로 실패하면 이유를 보고에 적고 끝냅니다.

## 막혔을 때 — Mac

- **확인이 끝날 때 종료 코드 139로 죽음**: 취소된 AI 작업이 종료 중에 신호를 보냈습니다. `_emit`에서 취소된 작업은 신호를 보내지 않습니다.
- **같은 139가 클립보드 테스트 뒤에 남**: 화면 없는(offscreen) Qt는 서식 클립보드가 남으면 종료 때 죽습니다. 키트 `conftest.py`가 지웁니다. 지우는 코드를 빼지 않습니다.
- **Notion에 붙였더니 글자 바탕까지 칠해짐**: HTML만 들어갔습니다. Notion 데스크톱 앱이 설치되어 있고 한 번 이상 로그인했는지 봅니다. `notion_ids()`가 `None`이면 HTML만 넣습니다.
- **앱 화면에 제목 배경이 안 보임**: `final_view.heading_colors = True`를 빠뜨렸습니다.
- **코드 칸 안의 `##`에도 이모지가 붙음**: ```` ``` ```` 안팎을 세며 바꿉니다.

## 막혔을 때 — Windows

- **Notion에 붙였더니 글자 바탕까지 칠해짐**: Windows는 같은 블록 형식을 `Chromium Web Custom MIME Data Format` 이름으로 넣습니다. 이 경로는 아직 실제 Notion에서 확인 전입니다. 안 되면 HTML로 붙고 글자 바탕이 생길 수 있습니다.
- **`notion.db`를 못 찾음**: `%APPDATA%\Notion\notion.db`를 봅니다. Microsoft Store판 Notion은 위치가 다를 수 있습니다. 그때는 HTML만 넣습니다.
- **붙여넣기 키**: Windows는 Ctrl+V입니다.
