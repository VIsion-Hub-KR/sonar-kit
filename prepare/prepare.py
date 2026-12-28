"""P0 사전 준비. 수업 전에 한 번 실행합니다. 두 번 실행해도 안전합니다.

하는 일: 1 운영체제 확인 → 2 Python 3.12 → 3 패키지 받기(잠금 파일 그대로) → 4 전사 엔진 받기
→ 5 마이크·화면 권한 시험 → 6 확인(checks/check_env.py).
실행: 키트 폴더의 `사전준비.command`(Mac) 또는 `사전준비.bat`(Windows)을 더블클릭합니다.
      또는 키트 폴더에서 `uv run --no-project --python 3.12 prepare/prepare.py`
전사 엔진: 예비 엔진 Whisper small(0.5GB)과 Cohere Nano(0.5GB)를 받고 이 컴퓨터에서 속도를 잽니다.
      메모리가 16GB 이상이고 충분히 빠르면 더 정확한 Cohere 2B(2.4GB)도 받아 씁니다.
      고른 엔진은 앱 데이터 models/engine.json에 적습니다. 앱이 이 파일을 읽습니다.
선택: `--light`를 붙이면 Cohere 2B를 받지 않습니다. `--all-models`를 붙이면 Whisper medium, large-v3-turbo도 받습니다.
마지막 줄: CHECK_OK P0 또는 CHECK_FAIL P0
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

PREPARE = Path(__file__).resolve().parent
KIT = PREPARE.parent
CHECKS = KIT / "checks"

BIG_MEMORY_GB = 15.0    # 16GB 컴퓨터는 15.x로 나오기도 합니다
BIG_SECONDS = 1.0       # 2B가 10초 음성을 이 시간 안에 처리해야 실시간 전사가 밀리지 않습니다
BIG_RATIO = 3.0         # 2B는 Nano보다 2.2~3.7배 느립니다. Nano 속도로 2B를 받을지 먼저 가늠합니다
BIG_DISK_GB = 8.0


def find_uv() -> str | None:
    found = shutil.which("uv")
    if found:
        return found
    name = "uv.exe" if sys.platform == "win32" else "uv"
    for path in [Path.home() / ".local" / "bin" / name, Path("/opt/homebrew/bin/uv"), Path("/usr/local/bin/uv")]:
        if path.is_file():
            return str(path)
    return None


def env() -> dict[str, str]:
    sys.path.insert(0, str(CHECKS))
    from check_env import python_request
    values = {**os.environ, "PYTHONIOENCODING": "utf-8", "UV_PYTHON": python_request()}
    values.pop("VIRTUAL_ENV", None)
    return values


def step(title: str) -> None:
    print(f"\n[{title}]", flush=True)


def run(args: list[str], **kwargs) -> bool:
    return subprocess.run(args, env=env(), **kwargs).returncode == 0


def memory_gb() -> float:
    if sys.platform == "win32":
        import ctypes

        class Status(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong),
                        *[(name, ctypes.c_ulonglong) for name in ("total", "free", "page_total", "page_free",
                                                                  "virtual_total", "virtual_free", "extended")]]
        status = Status(length=ctypes.sizeof(Status))
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
        return status.total / 1024 ** 3
    done = subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True)
    return int(done.stdout.strip() or 0) / 1024 ** 3


def intact(path: Path, spec: dict) -> bool:
    if not path.is_file() or path.stat().st_size != spec["size"]:
        return False
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest() == spec["sha256"]


def fetch(uv: str, spec: dict, target: Path) -> bool:
    """모델 파일 하나를 받습니다. 이미 온전히 있으면 다시 받지 않습니다."""
    path = target / spec["file"]
    if intact(path, spec):
        return True
    code = ("import sys; from huggingface_hub import hf_hub_download; "
            "hf_hub_download(sys.argv[1], sys.argv[2], revision=sys.argv[3], local_dir=sys.argv[4], "
            "force_download=sys.argv[5] == '1')")
    damaged = "1" if path.exists() else "0"
    return run([uv, "run", "--project", str(PREPARE), "--frozen", "python", "-c", code, spec["repo"], spec["file"],
                spec["revision"], str(target), damaged]) and intact(path, spec)


def choose_engine(uv: str, target: Path, light: bool = False) -> dict:
    """이 컴퓨터에서 직접 시험해 전사 엔진을 고릅니다. 새 엔진이 안 되면 예비 엔진(small)을 씁니다."""
    import check_env
    choice = {"model": "small", "backend": "auto"}
    nano = check_env.ENGINES["cohere-nano"]
    print("Cohere Nano를 받습니다(약 0.5GB).", flush=True)
    if not fetch(uv, nano, target):
        print("Cohere Nano를 받지 못했습니다. 예비 엔진 Whisper small을 씁니다.")
        return choice
    for backend in ("auto", "cpu"):  # 그래픽 장치에서 안 되면 CPU로 다시 시험합니다
        text, seconds, error = check_env.measure(uv, "cohere-nano", backend)
        if check_env.heard(text):
            choice = {"model": "cohere-nano", "backend": backend, "seconds_per_10s": seconds}
            break
        print(f"Cohere Nano 시험 실패({backend}): {error or '한국어 전사가 맞지 않습니다'}")
    if choice["model"] == "small":
        print("이 컴퓨터에서는 예비 엔진 Whisper small을 씁니다.")
        return choice
    memory, free = memory_gb(), shutil.disk_usage(target).free / 1024 ** 3
    print(f"속도: 10초 음성을 {choice['seconds_per_10s']:.2f}초에 처리합니다. 메모리 {memory:.0f}GB.", flush=True)
    big = check_env.ENGINES["cohere-2b"]
    if light or memory < BIG_MEMORY_GB or choice["seconds_per_10s"] * BIG_RATIO > BIG_SECONDS:
        return choice
    if free < BIG_DISK_GB and not (target / big["file"]).is_file():
        print(f"저장 공간이 {free:.0f}GB 남아 Cohere 2B는 받지 않습니다.")
        return choice
    print("빠른 컴퓨터입니다. 더 정확한 Cohere 2B를 받습니다(약 2.4GB).", flush=True)
    if not fetch(uv, big, target):
        print("Cohere 2B를 받지 못했습니다. Cohere Nano를 씁니다.")
        return choice
    text, seconds, error = check_env.measure(uv, "cohere-2b", choice["backend"])
    if check_env.heard(text) and seconds <= BIG_SECONDS:
        return {"model": "cohere-2b", "backend": choice["backend"], "seconds_per_10s": seconds}
    print(f"Cohere 2B는 이 컴퓨터에 맞지 않습니다({error or f'10초 음성에 {seconds:.2f}초'}). Cohere Nano를 씁니다.")
    return choice


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.path.insert(0, str(CHECKS))
    import check_env

    step("1/6 운영체제")
    problem = check_env.platform_problem()
    if problem:
        print(problem)
        print("CHECK_FAIL P0")
        return 1
    print(check_env.platform_name())

    uv = find_uv()
    if uv is None:
        print("uv를 찾지 못했습니다. 사전준비.command(Mac) 또는 사전준비.bat(Windows)으로 다시 실행해 주세요.")
        print("CHECK_FAIL P0")
        return 1

    step("2/6 Python 3.12")
    if not run([uv, "python", "install", check_env.python_request()]):
        print("Python 3.12를 받지 못했습니다. 인터넷 연결을 확인해 주세요.")
        print("CHECK_FAIL P0")
        return 1

    step("3/6 패키지 받기 (처음에는 몇 분 걸립니다)")
    if not run([uv, "sync", "--project", str(PREPARE), "--frozen", "--python", check_env.python_request()]):
        print("패키지를 받지 못했습니다. 인터넷 연결과 남은 저장 공간(5GB 이상)을 확인해 주세요.")
        print("CHECK_FAIL P0")
        return 1

    step("4/6 전사 엔진 받기 (이 컴퓨터에 맞게 고릅니다)")
    print("예비 엔진 Whisper small을 받습니다(약 0.5GB).", flush=True)
    models = ["small", "medium", "large-v3-turbo"] if "--all-models" in argv else ["small"]
    target = check_env.models_dir()
    target.mkdir(parents=True, exist_ok=True)
    for model in models:
        code = ("import sys; from faster_whisper.utils import download_model; "
                "download_model(sys.argv[1], cache_dir=sys.argv[2]); print('받음:', sys.argv[1])")
        if not run([uv, "run", "--project", str(PREPARE), "--frozen", "python", "-c", code, model, str(target)]):
            print(f"{model} 모델을 받지 못했습니다. 인터넷 연결을 확인하고 다시 실행해 주세요.")
            print("CHECK_FAIL P0")
            return 1
    choice = choose_engine(uv, target, light="--light" in argv)
    pending = target / "engine.json.tmp"
    pending.write_text(json.dumps(choice, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(pending, target / "engine.json")
    print("고른 전사 엔진:", check_env.ENGINES.get(choice["model"], {}).get("title", "Whisper small"))
    print("모델 위치:", target)

    step("5/6 마이크·화면 권한 시험")
    print(check_env.permission_guide())
    run([uv, "run", "--project", str(PREPARE), "--frozen", "--offline", "python", str(PREPARE / "permissions.py")])

    step("6/6 확인")
    ok = check_env.main() == 0
    print("CHECK_OK P0" if ok else "CHECK_FAIL P0")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
