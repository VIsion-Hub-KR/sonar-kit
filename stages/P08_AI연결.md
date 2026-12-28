# P8 AI 연결

## 목표

- [설정]에 "AI 연결·모델" 탭이 생깁니다. Codex와 Claude Code 중 고릅니다.
- 로그인 상태를 보여 주고, [OAuth 연결]로 구독 계정 로그인 화면을 브라우저에 엽니다.
- 계정이 쓸 수 있는 모델 목록을 CLI에서 읽습니다. 기본은 Codex·테라·추론 medium이고, 바꿀 수 있습니다.
- 앱은 토큰·비밀번호를 저장하지 않습니다. 로그인은 공식 CLI가 보관합니다.

## Codex가 할 일

1. `SPEC.md`의 "P8 AI 연결"을 읽습니다.
2. `checks/stages.json`의 `"P8"` 목록에서 새 테스트 `test_p08_ai.py`를 읽습니다. `conftest.py`, `helpers.py`, `fakes/`도 읽습니다.
   - `helpers.py`의 `fake_cli`, `use_fake_ai`, `read_log`와 `fakes/fake_ai_cli.py`(가짜 Codex·Claude)를 읽습니다.
   - 같은 파일 끝의 늦은 결과·취소 테스트 3개는 P24·P25 목록에 있습니다. 이 단계에서는 돌지 않습니다.
3. `ai/cli.py`를 만듭니다. `find_command`, `CliStatus`, `AIError`, `CodexCli`(app-server로 상태·모델·로그인, `exec`로 실행), `ClaudeCli`, `make_cli`입니다.
4. `ai/connections.py`에 상수(`FEATURES`, `PROVIDERS`, `EFFORTS`, `PREFERRED`), `Choice`, `Connections`를 만듭니다.
5. `ai/jobs.py`의 `AIJobs`를 만듭니다. 결과는 신호로 화면 스레드에 돌려줍니다. CLI가 없으면 오류만 알리고 녹음은 계속합니다.
6. `ui/settings_dialog.py`에 "AI 연결·모델" 탭을 더합니다. 상태·모델 확인과 로그인은 작업 스레드에서 합니다.
7. 확인을 통과하면 수강생에게 안내합니다: 앞에 열어 둔 앱 창을 닫고 `앱열기.command`(Mac)·`앱열기.bat`(Windows)을 더블클릭합니다.

## 확인 방법

- Codex가 키트 폴더에서 실행합니다.
  ```
  uv run --no-project --python 3.12 checks/run_check.py P8
  ```
  - `skipped`로 나오는 테스트는 실제 Codex 확인입니다. `run_check.py real`에서 돕니다.
- 수강생이 볼 것
  - [설정] → "AI 연결·모델"을 엽니다. 잠시 뒤 "Codex 연결됨"이 보입니다.
  - 모델 목록에 "자동 (…terra…)"와 계정의 모델들이 있습니다. 추론 수준은 medium입니다.
  - 서비스를 "Claude Code"로 바꿉니다. 설치돼 있지 않으면 "Claude Code CLI가 설치되어 있지 않습니다."가 보입니다.
  - "로그인이 필요합니다"가 보이면 [OAuth 연결]을 누릅니다. 브라우저에서 구독 계정으로 로그인합니다.

## 끝나는 조건

- 마지막 줄이 `CHECK_OK P8`입니다.

## 막혔을 때 — Mac

- **테스트가 진짜 Codex를 부름**: `from .cli import find_command`로 가져오면 테스트가 바꾼 가짜가 안 쓰입니다. `cli.find_command(...)`처럼 모듈 이름으로 부릅니다.
- **설정 창이 몇 초씩 멈춤**: `status()`·`models()`·`login()`을 화면 스레드에서 불렀습니다. 작업 스레드에서 부르고 결과는 신호로 보냅니다.
- **Codex 앱은 있는데 "설치되어 있지 않습니다"**: SPEC의 후보 경로를 봅니다. 다른 곳이면 환경 변수 `LECTURE_HELPER_CODEX`에 전체 경로를 넣습니다.
- **터미널에서는 Claude Code가 되는데 앱은 "설치되어 있지 않습니다"**: 더블클릭으로 연 앱은 터미널의 `PATH`를 받지 못합니다. SPEC "단단하게"의 찾는 순서를 모두 넣었는지 봅니다. 그래도 못 찾으면 터미널에서 `which claude`를 실행해 나온 폴더를 찾는 폴더에 더합니다.
- **모델 목록이 "자동"만 있음**: 로그인이 안 됐습니다. 터미널에서 Codex 로그인을 마친 뒤 탭을 다시 엽니다.
- **`test_settings_ai_tab`에서 토큰 글자가 나옴**: CLI 응답을 통째로 저장하지 않습니다. `provider`·`model`·`effort`·`models`만 저장합니다.

## 막혔을 때 — Windows

- **`'cp949' codec can't decode`(CLI 출력)**: `subprocess`에 `text=True, encoding="utf-8"`을 넣습니다. 확인 도구는 UTF-8 모드를 끕니다.
- **Codex CLI를 못 찾음**: Codex 앱이 설치됐는지 봅니다. PowerShell에서 `(Get-AppxPackage -Name OpenAI.Codex).InstallLocation`을 실행하면 설치 위치가 나옵니다. 그 안의 `app\resources\codex.exe`를 씁니다. 그래도 안 되면 `LECTURE_HELPER_CODEX`에 전체 경로를 넣습니다.
- **로그인 브라우저가 안 열림**: Windows 설정의 기본 앱에서 기본 브라우저를 정한 뒤 [OAuth 연결]을 다시 누릅니다.
- **PowerShell에서 한글이 깨져 보임**: 화면 글자만 깨진 것입니다. 마지막 줄 `CHECK_OK P8`을 봅니다.
