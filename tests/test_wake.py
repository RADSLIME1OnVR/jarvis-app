from collections import deque
import numpy as np
import pytest

from jarvis.commands import request_before
from jarvis.listen import NAMES, Ears


def ears(theme="tenna"):
    made = Ears.__new__(Ears)  # without loading the models
    made.typed = deque()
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
    assert ears().as_jarvis(heard, woken) == command


def test_only_the_tenna_theme_has_that_name():
    assert ears()._named("Tenna, open Steam") and ears()._named("Jarvis, open Steam")
    assert not ears(theme="jarvis")._named("Tenna, open Steam")
    assert not ears()._named("Ten of them are open")
    assert ears(theme="jarvis").as_jarvis("Tenna, open Steam", True) == "Tenna, open Steam"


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
    made.strict = False
    first = iter([score] + [0.0] * 500)
    made.wake = type("Wake", (), {"predict": lambda self, f: {"hey_jarvis_v0.1": next(first), "tenna": 0.0}, "reset": lambda self: None})()
    assert list(made.commands(frames, lambda: None, transcribe, lambda text: True)) == done


@pytest.mark.parametrize("score", [0.05, 0.4, 0.99])
@pytest.mark.parametrize("theme", ["jarvis", "tenna", "ultron"])
@pytest.mark.parametrize("said", ["Drawers are open.", "Hey drawers, open Steam.", "Travis, open Steam.", "Hey, draw the sword.", "Hey Chavez, over here.", "Hey Darwin, stop it.", "Hey Davis, open Steam.", "Service is slow.", "Hey tanner.", "Ten of them."])
def test_only_his_real_name_wakes_him(monkeypatch, score, theme, said):
    made, frames, transcribe = hearing(monkeypatch, said, "")
    made.theme = theme
    first = iter([score] + [0.0] * 500)
    made.wake = type("Wake", (), {"predict": lambda self, f: {"hey_jarvis_v0.1": next(first)}, "reset": lambda self: None})()
    assert not list(made.commands(frames, lambda: pytest.fail("he woke up"), transcribe, lambda text: True))


@pytest.mark.parametrize("score, ways, done", [(0.4, ["Hey drivers.", "Hey Jarvis."], True), (0.4, ["Hey drivers.", "Hey Travis."], False), (0.05, ["Yeah.", "Hey Jarvis."], False), (0.9, ["Hey Chavez.", "Hey Jarvis."], True)])
def test_he_listens_in_several_ways_for_his_name(monkeypatch, score, ways, done):
    made, frames, _ = hearing(monkeypatch, "", "")
    made.ways = lambda sound: iter(ways)
    first = iter([score] + [0.0] * 500)
    made.wake = type("Wake", (), {"predict": lambda self, f: {"hey_jarvis_v0.1": next(first)}, "reset": lambda self: None})()
    assert bool(list(made.commands(frames, lambda: None, lambda audio: "Hey drivers, open Steam.", lambda text: True))) is done


@pytest.mark.parametrize("sounds, said, answer", [(0.9, "Hey Darwin, stop it.", None), (0.9, "Hey Jarvis, stop it.", "Hey Jarvis, stop it."), (0.0, "Hey, that's nice.", "Hey, that's nice."), (0.9, "Travis is here.", "Travis is here.")])
def test_a_reply_to_somebody_else(monkeypatch, sounds, said, answer):
    made, frames, transcribe = hearing(monkeypatch, said, "")
    made.wake = type("Wake", (), {"predict": lambda self, f: {"hey_jarvis_v0.1": sounds}, "reset": lambda self: None})()
    assert made._reply(frames, lambda: None, transcribe, lambda text: True) == answer


def test_ultron_has_his_own_name():
    made = ears(theme="ultron")
    assert made.as_jarvis("Ultron, open Steam.", True) == "Jarvis, open Steam." and made.called == "Ultron"
    assert made.as_jarvis("Hey Altron, pause the music.", True) == "Hey Jarvis, pause the music."
    assert not made._named("Tenna, open Steam") and not ears(theme="tenna")._named("Ultron, open Steam")


@pytest.mark.parametrize(
    "before, after, request_",
    [
        ("Open Discord, ", ".", "Open Discord"),
        ("What time is it, ", "?", "What time is it"),
        ("We won. Can you clip that ", ", please.", "Can you clip that"),
        ("Open Discord. Hey ", ".", "Open Discord."),
        ("Turn the volume on, ", ".", "Turn the volume on"),
        ("Thank you, ", ".", "Thank you"),
        ("I told him about ", ".", ""),
        ("What do you know about ", "?", ""),
        ("My brother talked to ", ".", ""),
        ("Open Discord, ", ", what time is it?", ""),
        ("", ".", ""),
        ("Did you see the video of ", "?", ""),
    ],
)
def test_a_request_before_his_name(before, after, request_):
    assert request_before(before, after) == request_


@pytest.mark.parametrize("pause, last, done", [(2, True, ["Jarvis, open Discord"]), (15, True, []), (2, False, [])])
def test_his_name_may_come_last(monkeypatch, pause, last, done):
    """A frame of 1000 is the request, one of 2000 his name."""
    from jarvis import listen

    made, _, _ = hearing(monkeypatch, "", "")
    made.name_last = last
    made.wake = type("Wake", (), {"predict": lambda self, f: {"hey_jarvis_v0.1": 0.9 * (f[0] == 2000), "tenna": 0.0}, "reset": lambda self: None})()
    frame = lambda loud, n: [np.full(listen.FRAME, loud, np.int16)] * n  # noqa: E731

    def transcribe(audio):
        words = ("open Discord, " if (audio == 1000).sum() > 15 * listen.FRAME else "") + ("Jarvis." if (audio == 2000).any() else "")
        return words or "."

    frames = iter(frame(0, 10) + frame(1000, 20) + frame(0, pause) + frame(2000, 6) + frame(0, 70))
    heard = [t for t in made.commands(frames, lambda: None, transcribe, lambda text: False) if "open" in t]
    assert heard == done


@pytest.mark.parametrize(
    ("theme", "said", "every", "done"),
    [
        ("tenna", "Open Discord tenor.", True, ["Jarvis, Open Discord"]),
        ("ultron", "Open Discord, altron.", True, ["Jarvis, Open Discord"]),
        ("jarvis", "Open Discord, Jervis.", True, ["Jarvis, Open Discord"]),
        ("jarvis", "Open Discord, Tenna.", True, []),  # another theme's name
        ("jarvis", "I talked to Jarvis.", True, []),
        ("jarvis", "Open Discord, Travis.", True, []),
        ("tenna", "Fix the antenna.", True, []),
        ("jarvis", "Open the door for me.", True, []),
        ("jarvis", "Open Discord, Jarvis.", False, []),  # gaming mode, and nothing sounded like his name
    ],
)
def test_his_name_last_when_the_wake_model_misses_it(monkeypatch, theme, said, every, done):
    from jarvis import listen

    made, _, _ = hearing(monkeypatch, "", "")
    made.theme, made.every_sentence = theme, every
    made.wake = type("Wake", (), {"predict": lambda self, f: {"hey_jarvis_v0.1": 0.0, "tenna": 0.0}, "reset": lambda self: None})()
    frame = lambda loud, n: [np.full(listen.FRAME, loud, np.int16)] * n  # noqa: E731
    frames = iter(frame(0, 10) + frame(1000, 20) + frame(0, 60))
    assert list(made.commands(frames, lambda: None, lambda audio: said, lambda text: False)) == done


def test_a_long_story_is_not_written_down(monkeypatch):
    from jarvis import listen

    made, _, _ = hearing(monkeypatch, "", "")
    made.wake = type("Wake", (), {"predict": lambda self, f: {"hey_jarvis_v0.1": 0.0, "tenna": 0.0}, "reset": lambda self: None})()
    frames = [np.full(listen.FRAME, 1000, np.int16)] * 200 + [np.zeros(listen.FRAME, np.int16)] * 30
    assert not list(made.commands(iter(frames), lambda: None, lambda audio: pytest.fail("not this"), lambda text: False))
