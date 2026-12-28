"""P0 확인: 수업 중에 아무것도 내려받지 않아도 되는지 봅니다. `run_check.py P0`와 `prepare.py`가 씁니다.

확인: 운영체제, uv, Python 3.12, 받아 둔 패키지(인터넷 없이 설치되는지), 이 컴퓨터에 고른 전사 엔진,
      예비 엔진(Whisper small), 한국어 시험 음성 전사, 남은 저장 공간, Codex CLI(경고만).
"""
from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CHECKS = Path(__file__).resolve().parent
KIT = CHECKS.parent
PREPARE = KIT / "prepare"
FIXTURE = CHECKS / "tests" / "fixtures" / "korean-10s.wav"
EXPECTED = CHECKS / "tests" / "fixtures" / "korean-10s.txt"
APP_ID = "LectureHelper"

# 컴퓨터에 맞춰 고르는 전사 엔진. 판(revision)과 지문(sha256)을 고정해 늘 같은 파일을 받습니다.
# 파일 이름은 앱 `lecture_helper/asr/engine.py`의 COHERE_FILES와 같습니다. 라이선스: Apache-2.0
ENGINES = {
    "cohere-nano": {"title": "Cohere Nano", "repo": "handy-computer/cohere-transcribe-2.0-nano-gguf",
                    "revision": "e964315c3683c5c767418452ccce0819f455ac11",
                    "file": "cohere-transcribe-2.0-nano-Q8_0.gguf", "size": 527797280,
                    "sha256": "2afb16bce03e75f2c25aefc3dbc0eaba8734a98a6ddb3bba50147d6b6fcbcd89"},
    "cohere-2b": {"title": "Cohere 2B", "repo": "handy-computer/cohere-transcribe-2.0-gguf",
                  "revision": "c5ee570b152bafdede71a08da15a10526d889209",
                  "file": "cohere-transcribe-2.0-Q8_0.gguf", "size": 2352361856,
                  "sha256": "5541edf296d1c2eac72aa299d653ad750dc1161c8986e1a3df560c3f1507d9ca"},
}


def platform_name() -> str:
    if sys.platform == "darwin":
        return f"Mac {platform.mac_ver()[0]} ({'Apple Silicon' if apple_silicon() else 'Intel'})"
    if sys.platform == "win32":
        return f"Windows {platform.version()} ({platform.machine()})"
    return sys.platform


def platform_problem() -> str:
    """지원하지 않는 컴퓨터면 이유를, 지원하면 빈 문자열을 돌려줍니다."""
    if sys.platform == "darwin":
        major = int((platform.mac_ver()[0] or "0").split(".")[0])
        return "" if major >= 13 else "macOS 13 이상이 필요합니다. 컴퓨터 소리 수집(ScreenCaptureKit)이 13부터 됩니다."
    if sys.platform == "win32":
        machine = " ".join(os.environ.get(k, "") for k in
                           ("PROCESSOR_ARCHITEW6432", "PROCESSOR_ARCHITECTURE", "PROCESSOR_IDENTIFIER")).upper()
        if "ARM" in machine and not x64_emulation():  # x64 에뮬레이션으로 도는 Python도 잡는다
            return "Windows ARM 컴퓨터는 지원하지 않습니다. Intel·AMD Windows 또는 Mac을 써 주세요."
        build = int(platform.version().split(".")[-1] or 0)
        return "" if build >= 17763 else "Windows 10 버전 1809 이상이 필요합니다."
    return "Mac 또는 Windows에서만 쓸 수 있습니다."


def apple_silicon() -> bool:
    if sys.platform != "darwin":
        return False
    done = subprocess.run(["sysctl", "-n", "hw.optional.arm64"], capture_output=True, text=True)
    return done.stdout.strip() == "1"


def x64_emulation() -> bool:
    """키트 관리자 시험용: Windows ARM 가상 컴퓨터에서 x64 Python 에뮬레이션으로 기능만 확인합니다.
    수강생 안내에는 쓰지 않습니다(소리·속도는 판단하지 않음)."""
    return sys.platform == "win32" and os.environ.get("LECTURE_KIT_X64_EMULATION") == "1"


def python_request() -> str:
    """Apple Silicon Mac에서는 Intel용 Python(Rosetta)이 잡히지 않게 arm64 Python을 콕 집어 씁니다."""
    if x64_emulation():
        return "cpython-3.12-windows-x86_64-none"
    return "cpython-3.12-macos-aarch64-none" if apple_silicon() else "3.12"


def models_dir() -> Path:
    override = os.environ.get("LECTURE_HELPER_HOME")
    if override:
        return Path(override) / "models"
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    else:
        base = Path.home() / "Library" / "Application Support"
    return base / APP_ID / "models"


def chosen_engine() -> tuple[str, str]:
    """prepare.py가 models/engine.json에 적은 (모델, 장치). 없으면 예비 엔진 small."""
    try:
        data = json.loads((models_dir() / "engine.json").read_text(encoding="utf-8"))
        model, backend = data["model"], data.get("backend", "auto")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return "small", "auto"
    return (model, backend) if model in ENGINES and backend in ("auto", "cpu") else ("small", "auto")


def matched_words(text: str) -> tuple[int, int]:
    """시험 음성의 핵심 단어 가운데 나온 수와 전체 수."""
    words = [w.strip() for w in EXPECTED.read_text(encoding="utf-8").splitlines() if w.strip()]
    return sum(w in _normalize(text) for w in words), len(words)


def heard(text: str) -> bool:
    found, total = matched_words(text)
    return text != "" and found >= max(1, total - 1)


def permission_guide() -> str:
    if sys.platform == "darwin":
        return ("Mac: 마이크와 화면 기록 권한 창이 뜨면 [허용]을 누릅니다.\n"
                "  창이 안 뜨면 시스템 설정 > 개인정보 보호 및 보안 > 마이크, 화면 및 시스템 오디오 녹음에서\n"
                "  터미널(Terminal)과 Codex를 켭니다. 켠 뒤에는 그 앱을 다시 엽니다.")
    return ("Windows: 설정 > 개인 정보 및 보안 > 마이크에서 '마이크 액세스'와\n"
            "  '데스크톱 앱이 마이크에 액세스하도록 허용'을 켭니다.")


def find_uv() -> str | None:
    found = shutil.which("uv")
    if found:
        return found
    name = "uv.exe" if sys.platform == "win32" else "uv"
    for path in [Path.home() / ".local" / "bin" / name, Path("/opt/homebrew/bin/uv"), Path("/usr/local/bin/uv")]:
        if path.is_file():
            return str(path)
    return None


def _windows_codex() -> Path | None:
    """Windows의 Codex 앱은 MSIX 패키지입니다. 설치 위치를 PowerShell로 묻습니다(폴더 목록은 막혀 있음)."""
    try:
        done = subprocess.run(["powershell", "-NoProfile", "-Command",
                               "(Get-AppxPackage -Name OpenAI.Codex).InstallLocation"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
                              creationflags=0x08000000)
    except (OSError, subprocess.TimeoutExpired):
        return None
    location = done.stdout.strip().splitlines()[0] if done.stdout.strip() else ""
    path = Path(location) / "app" / "resources" / "codex.exe"
    return path if location and path.is_file() else None


def find_codex() -> Path | None:
    home = Path.home()
    if sys.platform == "win32":
        found = _windows_codex()
        if found:
            return found
    local = Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local"))
    if sys.platform == "darwin":
        candidates = [Path("/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex"),
                      Path("/Applications/Codex.app/Contents/Resources/codex"), home / ".local/bin/codex"]
    else:
        candidates = [local / "Programs/ChatGPT/resources/codex-cli/bin/codex.exe",
                      local / "Programs/Codex/resources/codex.exe", home / ".local/bin/codex.exe"]
    for path in candidates:
        if path.is_file():
            return path
    found = shutil.which("codex")
    return Path(found) if found else None


def _env() -> dict[str, str]:
    values = {**os.environ, "PYTHONIOENCODING": "utf-8", "UV_PYTHON": python_request()}
    values.pop("VIRTUAL_ENV", None)
    return values


def _normalize(text: str) -> str:
    return re.sub(r"[\s.,!?·]", "", text)


NATIVE = """
import sys
import numpy as np
from PySide6.QtWidgets import QApplication
from faster_whisper.vad import VadOptions, get_speech_timestamps
from livekit import rtc
import sounddevice, mss, imageio_ffmpeg
if sys.platform == "win32":
    import soundcard  # noqa: F401
get_speech_timestamps(np.zeros(16000, np.float32), VadOptions())
rtc.AudioProcessingModule(echo_cancellation=True)
assert imageio_ffmpeg.get_ffmpeg_exe()
print("NATIVE_OK")
"""

TRANSCRIBE = """
import sys
import numpy as np, soundfile as sf
from faster_whisper import WhisperModel
pcm, rate = sf.read(sys.argv[1], dtype="float32")
model = WhisperModel("small", device="cpu", compute_type="int8", download_root=sys.argv[2], local_files_only=True)
segments, _ = model.transcribe(pcm, language="ko", beam_size=1, vad_filter=False)
print("TEXT:" + "".join(s.text for s in segments).strip())
"""

# 앱과 같은 방식으로 엔진을 엽니다. SECONDS는 10초 음성 하나를 처리한 시간(세 번 중 가운데 값)입니다.
MEASURE = """
import sys, time
import numpy as np, soundfile as sf
import transcribe_cpp
pcm, rate = sf.read(sys.argv[1], dtype="float32")
session = transcribe_cpp.Model(sys.argv[2], backend=sys.argv[3]).session(n_threads=4)
text = session.run(pcm, language="ko").text.strip()
clip, times = np.resize(pcm, 160000), []
session.run(clip, language="ko")
for _ in range(3):
    started = time.perf_counter()
    session.run(clip, language="ko")
    times.append(time.perf_counter() - started)
print("TEXT:" + text)
print("SECONDS:%.3f" % sorted(times)[1])
"""


def measure(uv: str, model: str, backend: str) -> tuple[str, float, str]:
    """따로 띄운 프로세스에서 엔진을 시험합니다. (전사한 글, 10초 음성 처리 시간, 오류)"""
    path = models_dir() / ENGINES[model]["file"]
    try:
        done = subprocess.run([uv, "run", "--project", str(PREPARE), "--frozen", "--offline", "python", "-c", MEASURE,
                               str(FIXTURE), str(path), backend], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", env=_env(), timeout=180)
    except subprocess.TimeoutExpired:
        return "", 0.0, "3분 안에 끝나지 않았습니다"
    lines = dict(line.split(":", 1) for line in done.stdout.splitlines() if line.startswith(("TEXT:", "SECONDS:")))
    if done.returncode != 0 or "SECONDS" not in lines:
        return "", 0.0, done.stderr.strip()[-300:] or f"종료 코드 {done.returncode}"
    return lines["TEXT"], float(lines["SECONDS"]), ""


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    results: list[tuple[str, bool, str]] = []

    problem = platform_problem()
    results.append(("운영체제", not problem, problem or platform_name()))

    uv = find_uv()
    results.append(("uv", uv is not None, uv or "없음. 사전준비를 다시 실행해 주세요."))
    if uv is None:
        return report(results)

    python = subprocess.run([uv, "python", "find", python_request()], capture_output=True, text=True,
                            encoding="utf-8", errors="replace", env=_env())
    results.append(("Python 3.12", python.returncode == 0, python.stdout.strip() or "없음"))

    # 새 가상 환경을 인터넷 없이 만들어 봅니다. 수업 중 app/.venv를 만들 때와 같습니다.
    scratch = Path(tempfile.mkdtemp(prefix="lh-p0-"))
    fresh = {**_env(), "UV_PROJECT_ENVIRONMENT": str(scratch / "venv"), "UV_OFFLINE": "1"}
    offline = subprocess.run([uv, "sync", "--project", str(PREPARE), "--frozen", "--python", python_request()],
                             capture_output=True, text=True, encoding="utf-8", errors="replace", env=fresh)
    results.append(("받아 둔 패키지", offline.returncode == 0,
                    "인터넷 없이 새로 설치됩니다" if offline.returncode == 0 else offline.stderr.strip()[-300:]))
    if offline.returncode == 0:
        native = subprocess.run([uv, "run", "--project", str(PREPARE), "--frozen", "python", "-c", NATIVE],
                                capture_output=True, text=True, encoding="utf-8", errors="replace", env=fresh,
                                timeout=300)
        ok = "NATIVE_OK" in native.stdout
        hint = "" if ok or sys.platform != "win32" else " (Microsoft Visual C++ 재배포 패키지를 설치한 뒤 다시 실행해 주세요)"
        results.append(("화면·소리·말소리 감지 모듈", ok, "불러옵니다" if ok else native.stderr.strip()[-300:] + hint))
    shutil.rmtree(scratch, ignore_errors=True)

    models = models_dir()
    model, backend = chosen_engine()
    small = models / "models--Systran--faster-whisper-small"
    has_small = any(small.glob("snapshots/*/model.bin"))
    results.append(("예비 엔진 (Whisper small)", has_small, str(small) if has_small else f"없음: {small}"))

    if offline.returncode == 0 and model in ENGINES:
        text, seconds, error = measure(uv, model, backend)
        found, total = matched_words(text)
        results.append((f"전사 엔진 ({ENGINES[model]['title']})", heard(text),
                        f"핵심 단어 {found}/{total}, 10초 음성을 {seconds:.2f}초에 처리: {text[:60]}" if text
                        else error or "전사한 글이 없습니다"))
    if offline.returncode == 0 and has_small:
        done = subprocess.run([uv, "run", "--project", str(PREPARE), "--frozen", "--offline", "python", "-c",
                               TRANSCRIBE, str(FIXTURE), str(models)], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", env=_env(), timeout=600)
        text = next((line[5:] for line in done.stdout.splitlines() if line.startswith("TEXT:")), "")
        found, total = matched_words(text)
        name = "한국어 전사 (예비 엔진)" if model in ENGINES else "한국어 전사 (Whisper small)"
        results.append((name, heard(text), f"핵심 단어 {found}/{total}: {text[:60]}" if text else done.stderr[-300:]))

    free = shutil.disk_usage(KIT).free / 1024 ** 3
    results.append(("남은 저장 공간", free >= 3, f"{free:.1f}GB (3GB 이상 필요)"))

    codex = find_codex()
    print(f"- Codex CLI: {'찾음 ' + str(codex) if codex else '찾지 못함 (P8 AI 연결 단계에서 다시 확인합니다)'}")
    return report(results)


def report(results: list[tuple[str, bool, str]]) -> int:
    for name, ok, detail in results:
        print(f"- {name}: {'통과' if ok else '실패'} - {detail}")
    ok = all(ok for _, ok, _ in results)
    print("사전 준비가 끝났습니다." if ok else "실패한 항목을 고친 뒤 사전준비를 다시 실행해 주세요.")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
