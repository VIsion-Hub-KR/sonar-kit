import os
import subprocess
import sys
import types
from pathlib import Path

import pytest

from conftest import APP_ROOT, FIXTURES


def run_cli(*args, env=None):
    env = dict(env or os.environ, PYTHONIOENCODING="utf-8")  # 한국어 Windows(cp949)에서도 UTF-8로 주고받는다
    return subprocess.run([sys.executable, "-m", "lecture_helper", *args], cwd=APP_ROOT, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=300, env=env)


def test_self_test_prints_ok():
    result = run_cli("--self-test")
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().splitlines()[-1] == "SELF_TEST_OK"


def test_engine_language_is_korean():
    from lecture_helper.asr.engine import load_engine
    engine = load_engine()  # P0 기록(engine.json)이 없으면 예비 엔진
    assert engine.config.language == "ko"
    assert engine.config.model == "small"
    assert engine.config.compute_type == "int8"
    assert engine.config.beam_size == 1


def write_choice(home, text):
    (home / "models").mkdir(parents=True, exist_ok=True)
    (home / "models" / "engine.json").write_text(text, encoding="utf-8")


class OutputTruncated(RuntimeError):
    """transcribe-cpp가 길이 한도에서 멈출 때 내는 오류."""

    def __init__(self, partial_result):
        super().__init__("output truncated (status 18)")
        self.partial_result = partial_result


def fake_runtime(monkeypatch, run):
    """진짜 모델 없이 transcribe-cpp를 흉내 낸다."""
    opened = []

    class Session:
        def run(self, pcm, language):
            return types.SimpleNamespace(text=run(pcm, language))

    class Model:
        def __init__(self, path, backend="auto"):
            opened.append((Path(path).name, backend))

        def session(self, n_threads=0, n_ctx=0):
            assert 0 < n_ctx < 512  # 한도를 줄이지 않으면 되풀이가 512토큰까지 간다
            return Session()

    monkeypatch.setitem(sys.modules, "transcribe_cpp", types.SimpleNamespace(Model=Model, OutputTruncated=OutputTruncated))
    return opened


class Reserve:
    calls = 0

    def transcribe(self, pcm, sample_rate=16000):
        from lecture_helper.asr.engine import Segment
        self.calls += 1
        return [Segment(0.0, 1.0, "예비")]


def cohere_engine(home, choice='{"model": "cohere-nano", "backend": "cpu"}'):
    from lecture_helper.asr.engine import COHERE_FILES, load_engine
    write_choice(home, choice)
    for name in COHERE_FILES.values():
        (home / "models" / name).write_bytes(b"gguf")
    engine = load_engine()
    engine.reserve = Reserve()
    return engine


def test_engine_follows_prepared_choice(app_home, monkeypatch):
    import numpy as np
    opened = fake_runtime(monkeypatch, lambda pcm, language: f" {language} 문장 ")
    engine = cohere_engine(app_home)
    assert engine.config.model == "cohere-nano"
    segments = engine.transcribe(np.full(16000, 0.1, dtype=np.float32))
    assert [(s.start, s.end, s.text) for s in segments] == [(0.0, 1.0, "ko 문장")]
    engine.transcribe(np.full(16000, 0.1, dtype=np.float32))
    assert opened == [("cohere-transcribe-2.0-nano-Q8_0.gguf", "cpu")]  # 모델은 한 번만 연다
    assert engine.reserve.calls == 0


@pytest.mark.parametrize("text", ["", "[]", "{}", '{"model": "auto"}', '{"model": "없는 엔진"}',
                                  '{"model": "cohere-2b", "backend": "이상한 값"}'])
def test_unreadable_choice_uses_reserve(app_home, text):
    from lecture_helper.asr.engine import load_engine
    write_choice(app_home, text)
    assert load_engine().config.model == "small"


def test_explicit_model_ignores_prepared_choice(app_home):
    from lecture_helper.asr.engine import load_engine
    write_choice(app_home, '{"model": "cohere-nano"}')
    assert load_engine("medium").config.model == "medium"
    assert load_engine("cohere-2b").config.model == "cohere-2b"
    with pytest.raises(ValueError):
        load_engine("없는 엔진")


def test_silence_never_reaches_cohere(app_home, monkeypatch):
    import numpy as np
    opened = fake_runtime(monkeypatch, lambda pcm, language: "지어낸 말")
    engine = cohere_engine(app_home)
    assert engine.transcribe(np.zeros(16000, dtype=np.float32)) == []
    assert engine.transcribe(np.zeros(0, dtype=np.float32)) == []
    assert opened == [] and engine.reserve.calls == 0


def test_failed_cohere_continues_with_reserve(app_home, monkeypatch):
    import numpy as np
    tries = []

    def broken(pcm, language):
        tries.append(1)
        raise RuntimeError("장치 오류")

    fake_runtime(monkeypatch, broken)
    engine = cohere_engine(app_home)
    for _ in range(5):
        assert [s.text for s in engine.transcribe(np.full(16000, 0.1, dtype=np.float32))] == ["예비"]
    assert len(tries) == 3 and engine.reserve.calls == 5  # 세 번 실패하면 예비 엔진만 쓴다


def test_repeating_cohere_keeps_partial_text(app_home, monkeypatch):
    """같은 말을 되풀이하다 길이 한도에 걸려도 예비 엔진을 부르지 않고 Cohere를 계속 쓴다."""
    import numpy as np
    loop = "잘 들립니다. " + "이거 봐주세요. " * 60
    drift = " ".join(f"선수가 {word} 더 낫다." for word in ("훨씬", "정말", "조금", "아주") * 20)
    results = [types.SimpleNamespace(text=loop), types.SimpleNamespace(text=drift), None] * 3

    def looping(pcm, language):
        if results:
            raise OutputTruncated(results.pop(0))
        return "다음 문장"

    fake_runtime(monkeypatch, looping)
    engine = cohere_engine(app_home)
    audio = np.full(16000 * 2, 0.1, dtype=np.float32)
    for _ in range(3):
        assert [s.text for s in engine.transcribe(audio)] == ["잘 들립니다. 이거 봐주세요."]
        assert engine.transcribe(audio) == []  # 조금씩 바꿔 가며 되풀이한 글은 버린다
        assert engine.transcribe(audio) == []  # 나온 글이 없으면 빈 결과
    assert [s.text for s in engine.transcribe(audio)] == ["다음 문장"]
    assert engine.reserve.calls == 0 and engine.failures == 0


@pytest.mark.parametrize("text, expected", [
    ("갑자기 " * 80, "갑자기"),
    ("아, 네, " + "감사합니다. " * 6, "아, 네, 감사합니다."),
    ("맞아, 맞아, 맞아.", "맞아, 맞아, 맞아."),  # 사람이 하는 짧은 반복은 그대로 둔다
    ("네 네 네 네.", "네 네 네 네."),
    ("100000000000원", "100000000000원"),
    ("너무 맛있어요. \ufffd\ufffd캐시", "너무 맛있어요. 캐시"),  # 반쪽만 만들어진 글자는 뺀다
])
def test_repeated_words_are_kept_once(app_home, monkeypatch, text, expected):
    import numpy as np
    fake_runtime(monkeypatch, lambda pcm, language: text)
    segments = cohere_engine(app_home).transcribe(np.full(16000, 0.1, dtype=np.float32))
    assert [s.text for s in segments] == [expected]


def test_missing_cohere_file_uses_reserve(app_home, monkeypatch):
    import numpy as np
    from lecture_helper.asr.engine import load_engine
    opened = fake_runtime(monkeypatch, lambda pcm, language: "문장")
    write_choice(app_home, '{"model": "cohere-2b"}')
    engine = load_engine()
    engine.reserve = Reserve()
    assert [s.text for s in engine.transcribe(np.full(16000, 0.1, dtype=np.float32))] == ["예비"]
    assert opened == []


def test_models_dir_is_app_data(app_home):
    from lecture_helper import paths
    assert paths.app_data_dir() == app_home
    assert paths.models_dir() == app_home / "models"


def test_missing_model_asks_for_prepare():
    import numpy as np
    from lecture_helper.asr.engine import ModelMissingError, load_engine
    engine = load_engine()
    with pytest.raises(ModelMissingError) as info:
        engine.transcribe(np.zeros(16000, dtype=np.float32))
    assert "P0 사전 준비를 먼저 해 주세요" in str(info.value)


@pytest.mark.real
def test_transcribe_test_cli(real_models_dir):
    env = os.environ.copy()
    env["LECTURE_HELPER_HOME"] = str(real_models_dir.parent)
    result = run_cli("--transcribe-test", str(FIXTURES / "korean-10s.wav"), env=env)
    assert result.returncode == 0, result.stderr
    words = (FIXTURES / "korean-10s.txt").read_text(encoding="utf-8").split()
    assert sum(w in result.stdout for w in words) >= 2


@pytest.mark.real
def test_real_reserve_takes_over_a_broken_model(real_models_dir, app_home, monkeypatch):
    """고른 모델이 망가져도 같은 앱 안에서 Whisper small이 전사한다."""
    import soundfile as sf
    from lecture_helper import paths
    engine = cohere_engine(app_home)  # 내용이 gguf가 아닌 가짜 모델 파일
    monkeypatch.setattr(paths, "models_dir", lambda: app_home / "models")
    pcm, rate = sf.read(FIXTURES / "korean-10s.wav", dtype="float32")
    from lecture_helper.asr.engine import EngineConfig, FasterWhisperEngine
    engine.reserve = FasterWhisperEngine(EngineConfig())
    with pytest.raises(Exception):
        engine._load()
    monkeypatch.setattr(paths, "models_dir", lambda: real_models_dir)
    text = " ".join(s.text for s in engine.transcribe(pcm, rate))
    words = (FIXTURES / "korean-10s.txt").read_text(encoding="utf-8").split()
    assert sum(w in text for w in words) >= 2
