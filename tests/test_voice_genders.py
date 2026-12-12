import config


def test_blue_voices_have_their_gender():
    assert config.VOICE_GENDERS["blue-david"] == "male"
    assert config.VOICE_GENDERS["blue-noa"] == "female"
    assert sum(k.startswith("blue-") for k in config.VOICE_GENDERS) == 15
