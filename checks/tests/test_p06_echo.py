import numpy as np

from conftest import FIXTURES
from fakes.fake_asr import FakeTranscriber
from fakes.fake_audio import FakeSource, wav
from helpers import make_services
from lecture_helper.audio.echo import EchoCanceller
from lecture_helper.settings import Settings

SR = 16000


def db(x):
    return 10 * np.log10(np.mean(np.asarray(x, np.float64) ** 2) + 1e-12)


def run(canceller, mic, ref):
    out = [canceller.process(mic[i:i + 800], ref[i:i + 800]) for i in range(0, len(mic) - 800 + 1, 800)]
    return np.concatenate(out)


def lecture_audio(seconds=12):
    speech = wav(FIXTURES / "korean-10s.wav")
    return np.tile(speech, 3)[:SR * seconds].astype(np.float32)


def test_echo_reduced():
    far = lecture_audio()
    delay = int(0.040 * SR)
    echo = np.zeros_like(far)
    echo[delay:] = 0.5 * far[:-delay]
    echo = np.convolve(echo, [1, 0.3, 0.1], mode="same").astype(np.float32)
    out = run(EchoCanceller(enabled=True), echo, far)
    window = slice(SR * 6, SR * 11)
    assert db(echo[window]) - db(out[window]) >= 10.0


def test_near_speech_kept():
    near = lecture_audio()
    out = run(EchoCanceller(enabled=True), near, np.zeros_like(near))
    window = slice(SR * 3, SR * 11)
    assert abs(db(out[window]) - db(near[window])) <= 3.0


def test_disabled_is_passthrough():
    mic = (0.1 * np.ones(800)).astype(np.float32)
    assert np.array_equal(EchoCanceller(enabled=False).process(mic, np.zeros(800, np.float32)), mic)


def test_setting_default_on():
    assert Settings().echo_cancel is True


def test_controller_uses_system_as_reference(qtbot):
    from lecture_helper.session import LectureController
    calls = []

    class SpyCanceller:
        enabled = True

        def process(self, mic, ref):
            calls.append((mic.copy(), ref.copy()))
            return mic * 0

    mic = FakeSource("mic", 0.2 * np.ones(SR * 2, np.float32))
    system = FakeSource("system", 0.3 * np.ones(SR * 2, np.float32))
    services = make_services(make_sources=lambda s: [mic, system], make_engine=lambda s: FakeTranscriber(),
                             make_frame_capturer=lambda *a, **k: None, make_echo_canceller=lambda s: SpyCanceller())
    controller = LectureController(services, threaded=False)
    levels = []
    controller.level.connect(levels.append)
    controller.new_record()
    controller.start()
    for _ in range(20):  # 실제 입력처럼 번갈아 도착
        mic.push(0.05)
        system.push(0.05)
    controller.process_pending()
    controller.stop()
    assert calls and np.allclose(calls[0][1], 0.3)
    # 마이크는 0으로 지워졌고 컴퓨터 소리만 섞여 녹음된다
    assert levels and abs(levels[-1] - 0.3) < 1e-3
