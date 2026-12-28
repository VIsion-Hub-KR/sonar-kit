"""마이크 2초 녹음과 화면 한 장 찍기. 처음 실행하면 운영체제가 권한을 묻습니다. 결과는 참고용입니다."""
import sys

import numpy as np


def mic() -> None:
    import sounddevice as sd
    try:
        data = sd.rec(int(2 * 16000), samplerate=16000, channels=1, dtype="float32")
        sd.wait()
    except Exception as error:  # 장치 없음·권한 거부
        print("마이크: 열지 못했습니다 -", error)
        return
    level = float(np.sqrt(np.mean(np.square(data)))) if data.size else 0.0
    print(f"마이크: 소리 크기 {level:.4f}", "(소리가 들어옵니다)" if level > 0.0005 else "(소리가 거의 없습니다. 권한·장치를 확인해 주세요)")


def screen() -> None:
    import mss
    try:
        with mss.mss() as grabber:
            shot = grabber.grab(grabber.monitors[1])
        print(f"화면: {shot.width}x{shot.height} 한 장을 찍었습니다")
    except Exception as error:
        print("화면: 찍지 못했습니다 -", error)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print("2초 동안 아무 말이나 해 주세요.")
    mic()
    screen()
