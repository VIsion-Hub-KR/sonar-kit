# P19 AI 대화

## 목표

- [AI 대화] 탭에서 전사를 바탕으로 AI에게 바로 묻습니다. 대화는 기록에 저장됩니다.
- AI는 전사 내용을 먼저 쓰고, 그다음 전사에 없는 지식으로도 넓혀 답합니다.
- 카톡처럼 내 말은 오른쪽, AI 답은 왼쪽 말풍선입니다. 답의 마크다운은 기호 없이 그려집니다.
- 모델은 입력창 안쪽 아래에서 고릅니다. 기록 영역과 오른쪽 영역 사이 분할선을 움직이면 비율이 저장됩니다.

## Codex가 할 일

1. `SPEC.md`의 "P19 AI 대화"를 읽습니다.
2. `checks/stages.json`의 `"P19"` 목록에서 새 테스트 `test_p19_chat.py`를 읽습니다. `conftest.py`, `helpers.py`, `fakes/`도 읽습니다.
3. `lecture_helper/ai/prompts/chat.md`를 만듭니다.
   - 전사 먼저, 그다음 전사에 없는 내용도 확장, 강의 발언과 보충 구분.
4. `lecture_helper/features/chat.py`를 만듭니다.
   - `ChatMessage`, `messages_of`, `append_message`, `transcript_tail`, `build_chat_prompt`, `TRANSCRIPT_LIMIT = 60000`.
5. `lecture_helper/ui/chat_panel.py`를 만듭니다.
   - `render_html`: 내 말은 `align="right"`, AI 답은 `align="left"`.
   - `ChatPanel`: `chatView`, `chatInput`, `chatModelButton`, `chatSendButton`. 위를 읽는 중이면 스크롤을 내리지 않습니다.
6. `MainWindow`
   - [AI 대화] 탭의 빈 자리를 `ChatPanel`로 바꿉니다.
   - `ask(question)`으로 질문을 보냅니다. 추천 질문의 [보내기]도 여기로 옵니다.
   - `mainSplitter` 최소 너비(왼쪽 340, 오른쪽 280)와 `save_splitter()`를 더합니다.
   - 입력창 아래 모델 메뉴는 `set_assignment("chat", …)`로 저장합니다.
7. 확인을 통과하면 수강생에게 안내합니다: 앞에 열어 둔 앱 창을 닫고 `앱열기.command`(Mac)·`앱열기.bat`(Windows)을 더블클릭합니다.

## 확인 방법

- Codex가 키트 폴더에서 실행합니다.
  ```
  uv run --no-project --python 3.12 checks/run_check.py P19
  uv run --no-project --python 3.12 checks/run_check.py real P19
  ```
  - 단원 끝 실제 확인입니다: 실제 Codex 추천 질문. 실행 전에 한 줄로 알립니다. 1~3분 걸립니다.
- 수강생이 볼 것
  - [AI 대화]에 "이 내용을 내 일에 쓰려면?"을 적고 [보내기]를 누릅니다. 내 말은 오른쪽, 답은 왼쪽에 보입니다.
  - 답의 굵은 글씨·목록이 `**`, `-` 기호 없이 보입니다.
  - 추천 질문의 [보내기]를 누르면 [AI 대화] 탭으로 바뀌고 답이 옵니다.
  - 분할선을 옮기고 앱을 다시 엽니다. 비율이 그대로입니다.

## 끝나는 조건

- 마지막 줄이 `CHECK_OK P19`입니다.
- 실제 확인은 `CHECK_OK real P19`입니다. Codex 로그인 문제로 실패하면 이유를 보고에 적고 끝냅니다.

## 막혔을 때 — Mac

- **답의 `**` 기호가 그대로 보임**: 답은 `QTextDocument.setMarkdown`으로 바꾼 HTML을 넣습니다. 원문 복사는 마크다운 그대로입니다.
- **새 답이 오면 읽던 곳에서 맨 아래로 끌려감**: 다시 그리기 전에 스크롤이 맨 아래였을 때만 내립니다. 아니면 위치를 지킵니다.
- **보내도 답이 오지 않음**: 창의 `AIJobs`는 스레드에서 돕니다. 결과는 신호로 화면 스레드에 돌아옵니다. 실패면 붉은 말풍선 "AI 답을 받지 못했습니다: …"가 보입니다.
- **분할선을 끝까지 밀면 한쪽이 사라짐**: 왼쪽 `contentTabs` 최소 340, 오른쪽 `rightTabs` 최소 280을 둡니다.
- **긴 강의에서 요청이 너무 큼**: 전사는 끝에서부터 60000자까지만 넣습니다(`TRANSCRIPT_LIMIT`).

## 막혔을 때 — Windows

- **답이 엉뚱하거나 한글이 깨짐**: CLI에 프롬프트를 보낼 때 `encoding="utf-8"`인지 봅니다(P8 `ai/cli.py`).
- **Ctrl+Enter로 보내지지 않음**: 이 앱은 [보내기] 버튼으로 보냅니다. 입력창의 Ctrl+Enter는 보내기가 아닙니다.
- **`UnicodeDecodeError: 'cp949'`**: `chat.md`는 `encoding="utf-8"`로 읽습니다. 대화는 `record.json`에 UTF-8로 저장합니다.
- **PowerShell에서 한글이 깨져 보임**: `chcp 65001`을 먼저 실행합니다. 판단은 마지막 줄 `CHECK_OK P19`로 합니다.
