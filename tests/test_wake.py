import numpy as np
import pytest

from jarvis.listen import NAMES, Ears


def ears(theme="tenna"):
    made = Ears.__new__(Ears)  # without loading the models
    made.theme, made.called = theme, ""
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
        ("Hey Travis, open Steam.", True, "Hey Jarvis, open Steam."),
        ("Travis open Steam.", True, "Jarvis open Steam."),
        ("Garvis, open Steam.", True, "Jarvis, open Steam."),
        ("Hey Jarvis, tell Travis I'm late.", True, "Hey Jarvis, tell Travis I'm late."),
        ("Travis is coming over later.", True, "Travis is coming over later."),
        ("Travis's house is far away.", True, "Travis's house is far away."),
        ("Travis said yes.", False, "Travis said yes."),
    ],
)
def test_tenna_is_another_name_for_jarvis(heard, woken, command):
    assert ears()._as_jarvis(heard, woken) == command


def test_only_the_tenna_theme_has_that_name():
    assert ears()._named("Tenna, open Steam") and ears()._named("Jarvis, open Steam")
    assert not ears(theme="jarvis")._named("Tenna, open Steam")
    assert not ears()._named("Ten of them are open")
    assert ears(theme="jarvis")._as_jarvis("Tenna, open Steam", True) == "Tenna, open Steam"


def test_tenna_is_never_sure_by_sound_alone():
    made = ears()
    made.wake = type("Wake", (), {"predict": lambda self, frame: {"hey_jarvis_v0.1": 0.0, "tenna": 1.0}})()
    assert 0.03 < made._score(None) < 0.7
    made.theme = "ultron"
    assert made._score(None) == 0


def hearing(monkeypatch, mic_says, pc_says):
    """Ears with a pretend microphone: every frame is his name, then silence. A frame's number tells which sound it is."""
    from jarvis import listen

    made = ears()
    made.wake_threshold, made.keep_listening, made.saying = 0.03, False, str
    scores = iter([0.9] + [0.0] * 500)
    made.wake = type("Wake", (), {"predict": lambda self, f: {"hey_jarvis_v0.1": next(scores), "tenna": 0.0}, "reset": lambda self: None})()
    made.vad = type("Vad", (), {"predict": lambda self, f, frame_size: float(f[0] > 500), "reset_states": lambda self: None})()
    made.pc_sound = lambda seconds: [np.full(100, 7, np.int16)] if pc_says else []
    loud, quiet = np.full(listen.FRAME, 1000, np.int16), np.zeros(listen.FRAME, np.int16)
    frames = [loud] * 12 + [quiet] * 60 + [loud] * 12 + [quiet] * 60
    return made, iter(frames), lambda audio: pc_says if audio[0] == 7 else mic_says


@pytest.mark.parametrize(
    "pc_says, done",
    [("", ["Jarvis, open Steam."]), ("So I told him it was fine.", ["Jarvis, open Steam."]), ("Hey Jarvis, open Steam.", []), ("Hey Tenna.", [])],
)
def test_ignores_his_name_from_a_call(monkeypatch, pc_says, done):
    made, frames, transcribe = hearing(monkeypatch, "Jarvis, open Steam.", pc_says)
    assert list(made.commands(frames, lambda: None, transcribe, lambda text: True)) == done


@pytest.mark.parametrize("pc_says, answer", [("", "Yes, please do."), ("What are you up to?", "Yes, please do."), ("yes please do it", None)])
def test_a_call_is_not_the_users_answer(monkeypatch, pc_says, answer):
    made, frames, transcribe = hearing(monkeypatch, "Yes, please do.", pc_says)
    assert made._reply(frames, lambda: None, transcribe, lambda text: True) == answer


@pytest.mark.parametrize("score, said, done", [(0.2, "Travis, open Steam.", ["Jarvis, open Steam."]), (0.05, "Travis, open Steam.", []), (0.2, "Travis is here.", []), (0.05, "Jarvis, open Steam.", ["Jarvis, open Steam."])])
def test_misheard_name_needs_the_right_sound_too(monkeypatch, score, said, done):
    made, frames, transcribe = hearing(monkeypatch, said, "")
    first = iter([score] + [0.0] * 500)
    made.wake = type("Wake", (), {"predict": lambda self, f: {"hey_jarvis_v0.1": next(first), "tenna": 0.0}, "reset": lambda self: None})()
    assert list(made.commands(frames, lambda: None, transcribe, lambda text: True)) == done


def test_ultron_has_his_own_name():
    made = ears(theme="ultron")
    assert made._as_jarvis("Ultron, open Steam.", True) == "Jarvis, open Steam." and made.called == "Ultron"
    assert made._as_jarvis("Hey Altron, pause the music.", True) == "Hey Jarvis, pause the music."
    assert not made._named("Tenna, open Steam") and not ears(theme="tenna")._named("Ultron, open Steam")
