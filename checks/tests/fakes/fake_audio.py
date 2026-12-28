import numpy as np
import soundfile as sf

from lecture_helper.audio.sources import DeviceLostError

FRAME = 800  # 50ms at 16kHz


class FakeSource:
    """테스트가 직접 프레임을 밀어 넣는 소리 입력."""

    def __init__(self, name="mic", pcm=None):
        self.name = name
        self.pcm = np.zeros(0, dtype=np.float32) if pcm is None else np.asarray(pcm, dtype=np.float32)
        self.callback = None
        self.on_error = None
        self.running = False
        self.position = 0

    def start(self, callback, on_error=None):
        self.callback, self.on_error, self.running = callback, on_error, True

    def stop(self):
        self.running = False

    def push(self, seconds: float) -> None:
        """다음 seconds 분량을 50ms 프레임으로 보낸다. 남은 음성이 없으면 무음."""
        frames = int(round(seconds * 16000 / FRAME))
        for _ in range(frames):
            chunk = self.pcm[self.position:self.position + FRAME]
            self.position += FRAME
            if chunk.size < FRAME:
                chunk = np.pad(chunk, (0, FRAME - chunk.size))
            if self.running:
                self.callback(chunk)

    def fail(self):
        self.running = False
        if self.on_error:
            self.on_error(DeviceLostError("입력 장치가 연결 해제되었습니다."))


def wav(path) -> np.ndarray:
    pcm, rate = sf.read(path, dtype="float32", always_2d=False)
    assert rate == 16000
    return pcm
