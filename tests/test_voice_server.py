import struct

import numpy as np
import pytest

from scripts import voice_server as vs


def test_gender_ids_follow_renikud():
    assert vs.gender_id("male") == 1
    assert vs.gender_id("female") == 2
    assert vs.gender_id(None) == 0
    assert vs.gender_id("other") == 0


def test_a_request_gives_text_voice_and_both_genders():
    body = {"input": "ומה למדת מזה?", "voice": "david", "speaker_gender": "male", "listener_gender": "female"}
    assert vs.parse_request(body) == ("ומה למדת מזה?", "david", 1, 2)


def test_genders_are_optional():
    assert vs.parse_request({"input": "שלום", "voice": "noa"}) == ("שלום", "noa", 0, 0)


@pytest.mark.parametrize("body", [{"input": "", "voice": "david"}, {"input": "שלום", "voice": "Charon"}, {"voice": "david"}])
def test_a_bad_request_is_refused(body):
    with pytest.raises(ValueError):
        vs.parse_request(body)


def test_the_wav_is_16_bit_mono_at_the_given_rate():
    wav = vs.wav_bytes(np.zeros(441, dtype=np.float32), 44100)
    channels, rate = struct.unpack("<HI", wav[22:28])
    bits = struct.unpack("<H", wav[34:36])[0]
    assert (wav[:4], wav[8:12], channels, rate, bits) == (b"RIFF", b"WAVE", 1, 44100, 16)
    assert struct.unpack("<I", wav[40:44])[0] == 441 * 2
    assert len(wav) == 44 + 441 * 2


def test_loud_samples_are_clipped_not_wrapped():
    wav = vs.wav_bytes(np.array([2.0, -2.0], dtype=np.float32), 16000)
    assert struct.unpack("<hh", wav[44:48]) == (32767, -32767)
