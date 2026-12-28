from lecture_helper.audio.devices import InputDevice


def two_mics():
    return [InputDevice(id="0", name="MacBook Pro 마이크", default=True),
            InputDevice(id="1", name="USB 마이크", default=False)]
