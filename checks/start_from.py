"""출발점에서 시작: 키트 폴더에서 `uv run --no-project --python 3.12 checks/start_from.py P<n>`

1. 지금의 app/을 지우지 않고 app_보관_<날짜-시각>으로 이름을 바꿉니다.
2. starts/P<n>.zip을 app/으로 풉니다(n-1번까지 끝난 앱과 PROGRESS.md).
3. PROGRESS.md의 운영체제 줄을 이 컴퓨터에 맞게 씁니다.
마지막 줄: START_OK P<n> 또는 START_FAIL P<n>
"수강생이 'P<n>부터 시작해 줘'라고 했을 때"만 씁니다. 제작 중에 starts/를 풀거나 읽지 않습니다.
"""
from __future__ import annotations

import sys
import time
import zipfile
from pathlib import Path

CHECKS = Path(__file__).resolve().parent
KIT = CHECKS.parent
APP = KIT / "app"


def os_line() -> str:
    sys.path.insert(0, str(CHECKS))
    from check_env import apple_silicon
    if sys.platform == "darwin":
        return "Mac (Apple Silicon)" if apple_silicon() else "Mac (Intel)"
    return "Windows"


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    key = argv[0].upper() if argv else ""
    n = int(key[1:]) if key.startswith("P") and key[1:].isdigit() else 0
    archive = KIT / "starts" / f"P{n}.zip"
    if not 2 <= n <= 32 or not archive.is_file():
        print("사용법: uv run --no-project --python 3.12 checks/start_from.py P<n>  (n = 2~32)")
        return 2
    if APP.exists():
        kept = KIT / f"app_보관_{time.strftime('%Y%m%d-%H%M%S')}"
        try:
            APP.rename(kept)
        except OSError as error:
            print(f"app/ 이름을 바꾸지 못했습니다: {error}")
            print("열려 있는 Sonar 창과 터미널 창을 닫고 다시 실행해 주세요.")
            print(f"START_FAIL P{n}")
            return 1
        print(f"지금까지의 app/은 {kept.name}으로 보관했습니다.")
    with zipfile.ZipFile(archive) as zipped:
        zipped.extractall(APP)
    (APP / ".kit_start").write_text(f"P{n}\n", encoding="utf-8")  # 확인 도구가 출발점에서 받은 파일을 알아보게
    progress = APP / "PROGRESS.md"
    lines = progress.read_text(encoding="utf-8").splitlines()
    lines = [f"- 운영체제: {os_line()}" if line.startswith("- 운영체제:") else line for line in lines]
    progress.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"P{n - 1}까지 만든 앱을 app/에 놓았습니다.")
    print(f"START_OK P{n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
