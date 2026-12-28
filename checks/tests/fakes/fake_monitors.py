from lecture_helper.screen.monitors import Monitor


def two_monitors():
    return [Monitor(id="m1", name="내장 디스플레이", x=0, y=0, width=1512, height=982, scale=2.0, primary=True),
            Monitor(id="m2", name="외장 모니터", x=1512, y=0, width=2560, height=1440, scale=1.0, primary=False)]
