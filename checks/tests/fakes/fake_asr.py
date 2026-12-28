import numpy as np

from lecture_helper.asr.engine import Segment


class FakeTranscriber:
    """소리가 있으면 정해진 문장을 돌려준다. 호출 횟수를 센다."""

    def __init__(self, texts=None):
        self.calls = 0
        self.texts = list(texts or [])

    def transcribe(self, pcm, sample_rate=16000):
        self.calls += 1
        pcm = np.asarray(pcm, dtype=np.float32)
        if pcm.size == 0 or float(np.sqrt(np.mean(pcm ** 2))) < 0.001:
            return []
        text = self.texts.pop(0) if self.texts else f"가짜 문장 {self.calls}"
        return [Segment(0.0, pcm.size / sample_rate, text)]
