"""단계 확인: 키트 폴더에서 `uv run --no-project --python 3.12 checks/run_check.py <단계>`

확인 키: P0(사전 준비), P2 ~ P32(프롬프트별 제작, P02처럼 써도 됨), all(= P32),
         --list P<n>(그 번호에서 새로 생긴 테스트만 보기. stages.json을 통째로 읽지 않아도 됩니다),
         real P<n>(실제 확인: 실제 한국어 전사·실제 Codex 요청·앱 묶기. 인터넷과 Codex 로그인이 필요합니다).
         real P<n>은 바로 앞 단원 끝(7·13·19·25) 뒤에 생긴 실제 확인만 돌립니다. Codex 사용량을 아끼기 위해서입니다.
키마다 돌릴 테스트 목록이 stages.json에 있다. 앞 단계의 테스트도 함께 돈다(누적).
마지막 줄은 항상 `CHECK_OK <단계>` 또는 `CHECK_FAIL <단계>`이다.
이 폴더(checks/)의 파일은 고치지 않는다. 확인 기준이 바뀌기 때문이다.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

CHECKS = Path(__file__).resolve().parent
KIT = CHECKS.parent
APP = KIT / "app"
STAGES = json.loads((CHECKS / "stages.json").read_text(encoding="utf-8"))
UNIT_ENDS = (7, 13, 19, 25, 32)
CODE_DIRS = ("lecture_helper/", "packaging/", "scripts/")  # 복사 감지는 Codex가 직접 쓰는 코드만 봅니다


def find_uv() -> str | None:
    if os.environ.get("UV") and Path(os.environ["UV"]).is_file():  # uv run이 자기 위치를 알려 줍니다
        return os.environ["UV"]
    found = shutil.which("uv")
    if found:
        return found
    name = "uv.exe" if sys.platform == "win32" else "uv"
    for path in [Path.home() / ".local" / "bin" / name, Path("/opt/homebrew/bin/uv"), Path("/usr/local/bin/uv")]:
        if path.is_file():
            return str(path)
    return None


def nodes_for(key: str) -> list[str]:
    return [str(CHECKS / "tests" / node.split("::")[0]) + "::" + node.split("::")[1] for node in STAGES[key]]


def real_nodes(stage: str) -> list[str]:
    n = int(stage[1:])
    before = max((end for end in UNIT_ENDS if end < n), default=None)
    done = set(nodes_for(f"P{before}")) if before else set()
    return [node for node in nodes_for(stage) if node not in done]


def pytest_command(uv: str, stage: str, real: bool = False) -> list[str]:
    base = [uv, "run", "--project", str(APP), "python", "-m", "pytest", "-c", str(CHECKS / "pytest.ini"),
            "--rootdir", str(CHECKS), "-p", "no:cacheprovider", "-q", "-rfE"]
    if real:
        return base + ["--run-real", "-m", "real", *real_nodes(stage)]
    return base + nodes_for(stage)


def pytest_env() -> dict[str, str]:
    """UTF-8 모드는 켜지 않는다. 한국어 Windows(cp949)에서 encoding을 빠뜨린 파일 읽기·쓰기를 찾기 위해서다."""
    sys.path.insert(0, str(CHECKS))
    from check_env import python_request
    env = {**os.environ, "LECTURE_HELPER_APP_ROOT": str(APP), "QT_QPA_PLATFORM": "offscreen",
           "PYTHONIOENCODING": "utf-8", "UV_PYTHON": python_request(),
           "UV_OFFLINE": "1", "UV_FROZEN": "1"}  # 수업 중에는 받아 둔 패키지만 씁니다
    env.pop("PYTHONUTF8", None)
    env.pop("VIRTUAL_ENV", None)
    return env


def copied_from_next_start(stage: str) -> list[str]:
    """이번 번호에서 새로 생기는 코드를 다음 출발점에서 그대로 복사한 파일을 찾습니다(지문 비교)."""
    manifest_path = KIT / "starts" / "manifest.json"
    if not manifest_path.is_file():
        return []
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    n = int(stage[1:])
    later, before = manifest.get(f"P{n + 1}"), manifest.get(f"P{n}", {})
    if not later:
        return []
    marker = APP / ".kit_start"  # checks/start_from.py가 남긴 출발점 번호
    start = manifest.get(marker.read_text(encoding="utf-8").strip(), {}) if marker.is_file() else {}
    copied = []
    for name, (sha, size) in later.items():
        if not name.startswith(CODE_DIRS) or not name.endswith(".py"):
            continue  # 파이썬 코드만 봅니다. pyproject.toml·uv.lock(P2)과 지시문 .md(참고 파일)는 그대로 복사합니다
        if size < 200 or before.get(name, [None])[0] == sha or start.get(name, [None])[0] == sha:
            continue  # 짧은 파일, 이번 번호에서 바뀌지 않은 파일, 출발점에서 받은 그대로인 파일
        path = APP / name
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == sha:
            copied.append(name)
    return copied


def run_tests(stage: str, real: bool = False) -> bool:
    if not (APP / "pyproject.toml").is_file():
        print("app/pyproject.toml이 없습니다. P2에서 app/ 프로젝트를 먼저 만드세요.")
        return False
    uv = find_uv()
    if uv is None:
        print("uv를 찾지 못했습니다. P0 사전 준비를 먼저 하세요.")
        return False
    if real:
        print(f"[실제 확인 {stage}] 실제 전사 엔진·Codex로 확인합니다. 몇 분 걸릴 수 있습니다.", flush=True)
        code = subprocess.run(pytest_command(uv, stage, real=True), cwd=APP, env=pytest_env()).returncode
        return code in (0, 5)  # 5 = 이 단계까지는 실제 확인 테스트가 없음
    copied = copied_from_next_start(stage)
    if copied:
        print("다음 출발점(starts/)의 코드를 그대로 복사한 파일이 있습니다. 이 키트는 Codex가 직접 만듭니다.")
        for name in copied:
            print(f"- {name}")
        print("이 파일을 SPEC과 테스트를 보고 직접 다시 만든 뒤 확인하세요.")
        return False
    print(f"[확인 {stage}] 테스트 {len(STAGES[stage])}개를 실행합니다.", flush=True)
    code = subprocess.run(pytest_command(uv, stage), cwd=APP, env=pytest_env()).returncode
    if code not in (0, 1):  # 1 = 테스트 실패. 그 밖은 설치·실행 문제
        print("테스트를 실행하지 못했습니다. 패키지가 없으면 P0 사전 준비를 먼저 하세요"
              "(사전준비.command 또는 사전준비.bat).")
    return code == 0


def new_tests(stage: str) -> list[str]:
    n = int(stage[1:])
    before = set(STAGES.get(f"P{n - 1}", [])) if n > 2 else set()
    return [node for node in STAGES[stage] if node not in before]


def normalize(key: str) -> str:
    key = key.upper()
    return f"P{int(key[1:])}" if key.startswith("P") and key[1:].isdigit() else key


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):  # Windows에서 출력을 읽는 쪽(Codex)이 한글을 깨뜨리지 않게
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    stage = normalize(argv[0]) if argv else ""
    if stage == "ALL":
        stage = "P32"
    if stage == "--LIST":
        target = normalize(argv[1]) if len(argv) > 1 else ""
        if target not in STAGES:
            print("사용법: uv run --no-project --python 3.12 checks/run_check.py --list P<n>")
            return 2
        for node in new_tests(target):
            print(node)
        return 0
    if stage == "REAL":
        target = normalize(argv[1]) if len(argv) > 1 else ""
        if target not in STAGES:
            print("사용법: uv run --no-project --python 3.12 checks/run_check.py real P<n>  (번호를 꼭 붙입니다)")
            return 2
        ok = run_tests(target, real=True)
        print(f"CHECK_OK real {target}" if ok else f"CHECK_FAIL real {target}")
        return 0 if ok else 1
    if stage == "P0":
        sys.path.insert(0, str(CHECKS))
        from check_env import main as check_env
        ok = check_env() == 0
    elif stage in STAGES:
        ok = run_tests(stage)
    else:
        print("사용법: uv run --no-project --python 3.12 checks/run_check.py <P0|P2~P32|all|real P<n>>")
        return 2
    print(f"CHECK_OK {stage}" if ok else f"CHECK_FAIL {stage}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
