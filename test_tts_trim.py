"""Checks for the end-of-take trimming in tts_generator.py.

Run: .venv/bin/python test_tts_trim.py   (no API calls, no pytest needed)
"""
import math
import struct

import tts_generator as t

RATE = t.PCM_SAMPLE_RATE


def tone(ms, amp=12000, hz=220):
    n = RATE * ms // 1000
    return b"".join(struct.pack("<h", int(amp * math.sin(2 * math.pi * hz * i / RATE))) for i in range(n))


def silence(ms):
    return b"\x00\x00" * (RATE * ms // 1000)


def ms(pcm):
    return len(pcm) * 1000 // (RATE * t.PCM_SAMPLE_WIDTH)


def test_final_vowel_after_a_stop_is_kept():
    # "kuudel-t-a": a word, the silent closure of the 't', then the final 'a' (60 ms).
    take = tone(400) + silence(30) + tone(60)
    assert ms(t._trim_end_click(take)) == ms(take), "the final vowel was cut as if it were a click"


def test_a_click_after_silence_is_removed():
    # A finished word, silence, then a 10 ms spike at the very end: that is a click.
    take = tone(400) + silence(100) + tone(10, amp=20000, hz=3000)
    trimmed = t._trim_end_click(take)
    assert ms(trimmed) == ms(take) - 10, ms(take) - ms(trimmed)
    assert not t._ends_mid_sound(trimmed)


def test_a_take_that_fades_out_is_untouched():
    take = tone(400) + silence(120)
    assert t._trim_end_click(take) == take


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
