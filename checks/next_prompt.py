"""다음 프롬프트 원문 출력: `uv run --no-project --python 3.12 checks/next_prompt.py <번호>`

interview/프롬프트.md의 그 번호 원문을 한 글자도 바꾸지 않고 출력합니다.
Codex는 답변 끝 "다음에 입력할 프롬프트" 칸에 이 출력을 그대로 넣습니다.
"""
import re
import sys
from pathlib import Path

PROMPTS = Path(__file__).resolve().parent.parent / "interview" / "프롬프트.md"


def prompt(n: int) -> str | None:
    text = PROMPTS.read_text(encoding="utf-8")
    match = re.search(rf"^## {n}\n.*?```text\n(.*?)\n```", text, re.S | re.M)
    return match.group(1) if match else None


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    found = prompt(int(argv[0])) if argv and argv[0].isdigit() else None
    if found is None:
        print("사용법: uv run --no-project --python 3.12 checks/next_prompt.py <1~32>")
        return 2
    print(found)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
