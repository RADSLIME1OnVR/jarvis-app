import pytest

from jarvis.listen import TENNA_MODEL, Ears


def ears(tenna=True):
    made = Ears.__new__(Ears)  # without loading the models
    made.tenna, made.called_tenna = tenna, False
    return made


@pytest.mark.parametrize(
    "heard, woken, command",
    [
        ("Tenna, open Discord.", True, "Jarvis, open Discord."),
        ("Tenor opened Discord.", True, "Jarvis open Discord."),
        ("Hey Tenna, what time is it?", True, "Hey Jarvis, what time is it?"),
        ("Tena, change into Jarvis.", True, "Jarvis, change into Jarvis."),
        ("Jarvis, change into Tenna.", True, "Jarvis, change into Tenna."),
        ("Change into Tenna.", False, "Change into Tenna."),  # a reply without a wake word
        ("Tenna, thank you.", False, "Jarvis, thank you."),
    ],
)
def test_tenna_is_another_name_for_jarvis(heard, woken, command):
    assert ears()._as_jarvis(heard, woken) == command


def test_only_the_tenna_theme_has_that_name():
    assert ears()._named("Tenna, open Steam") and ears()._named("Jarvis, open Steam")
    assert not ears(tenna=False)._named("Tenna, open Steam")
    assert not ears()._named("Ten of them are open")
    assert ears(tenna=False)._as_jarvis("Tenna, open Steam", True) == "Tenna, open Steam"


def test_tenna_is_never_sure_by_sound_alone():
    made = ears()
    made.wake = type("Wake", (), {"predict": lambda self, frame: {"hey_jarvis_v0.1": 0.0, TENNA_MODEL.stem: 1.0}})()
    assert 0.03 < made._score(None) < 0.7
    made.tenna = False
    assert made._score(None) == 0
