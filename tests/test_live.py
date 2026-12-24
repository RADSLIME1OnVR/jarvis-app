import time

import pytest

from jarvis import brain, experimental, games, live, load, sight
from jarvis.commands import Reply
from jarvis.modes import GAMING, NORMAL


class Eyes:
    """A brain that says what it is told to."""

    can_see = True

    def __init__(self, *answers):
        self.answers, self.asked, self.watched = list(answers), [], []
        self.personality = type("P", (), {"who": "Jarvis"})

    def _chat(self, messages, **how):
        self.asked.append(messages)
        return {"content": self.answers.pop(0) if self.answers else "nothing"}

    def _spoken(self, answer):
        return answer["content"]

    def _character(self):
        return ""

    def _said_before(self, words):
        return False

    def watch(self, wanted):
        self.watched.append(wanted)

    def slow_eyes(self):
        return False


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(live, "_watch", lambda run: None)
    monkeypatch.setattr(live, "_talk", lambda run: None)
    monkeypatch.setattr(live, "tell", lambda words: None)
    monkeypatch.setattr(live, "sign", lambda: None)
    monkeypatch.setattr(live, "running", True)
    monkeypatch.setattr(games, "now", lambda: None)
    monkeypatch.setattr(sight, "smaller", lambda pictures: [f"{data.decode()}:{widest}" for data, widest in pictures])
    yield
    live.stop()


def ask(text, brain=None):
    return experimental.handle_experimental(text, brain)


@pytest.mark.parametrize("text", ["Watch my screen", "Jarvis, can you watch what I'm doing?", "start watching my game", "live vision", "turn on live video vision", "watch me play Terraria", "keep an eye on my screen", "Watch along with me"])
def test_starts(text):
    eyes = Eyes()
    assert "watching" in ask(text, eyes).text
    assert live.on() and not live.commenting() and eyes.watched == [True]
    assert ask("stop watching", eyes).text == "OK, I stopped watching."
    assert not live.on() and eyes.watched == [True, False]


@pytest.mark.parametrize("text", ["look at my screen", "watch a video about cats", "watch YouTube", "what's on my screen?", "open live chat", "tell me when my download is done", "tell me when Robin messages me", "follow Robin on Twitch", "stop", "recap", "what did I miss"])
def test_other_requests_stay_what_they_are(text):
    assert not live.is_about(experimental.normalize(text))


def test_comments_and_just_watching():
    ask("comment on my game", Eyes())
    assert live.commenting()
    assert "only watch" in ask("stop commenting", Eyes()).text
    assert live.on() and not live.commenting()


def test_needs_eyes():
    blind = Eyes()
    blind.can_see = False
    assert "turned off" in ask("watch my screen", blind).text
    assert "need my brain" in ask("watch my screen").text
    assert not live.on()


def test_three_moments(monkeypatch):
    now = time.monotonic()
    live._frames.extend((now - ago, str(ago).encode()) for ago in (60, 12, 9, 6, 3, 0))
    assert [data for _, data in live.moments()] == [b"9", b"6", b"0"]
    small, order = live.pictures(1920)
    assert small == ["9:640", "6:640", "0:1920"]
    assert "9 seconds ago, 6 seconds ago, and right now" in order
    live._frames.clear()
    assert live.pictures() == ([], "")


def test_which_questions_are_about_the_screen():
    ask("watch my screen", Eyes())
    live._keep(b"x")
    for text in ("What just happened?", "What should I do?", "who is that?", "am I winning?"):
        assert live.fits(text)
    for text in ("What's the weather like?", "How tall is the Eiffel Tower?", "What time is it now?"):
        assert not live.fits(text)
    live.stop()
    assert not live.fits("What just happened?") and not live._frames and not live._past


def test_recap():
    eyes = Eyes("You beat the slime.")
    ask("watch my screen", eyes)
    live._keep(b"one")
    assert "just started" in ask("recap", eyes).text
    live._past.append((time.monotonic(), b"two"))
    assert ask("recap", eyes) == Reply("You beat the slime.", chat=True)


def test_waits_for_something():
    eyes = Eyes('{"on_the_screen": "a menu", "answer": "no"}', '{"on_the_screen": "victory", "answer": "yes"}', "oops")
    assert "victory screen" in ask("tell me when you see a victory screen", eyes).text
    assert live.on() and live._waiting_for == "a victory screen"
    live._keep(b"x")
    assert [live._is_there("a victory screen") for _ in range(3)] == [False, True, False]
    ask("stop looking for the victory screen", eyes)
    assert live.on() and not live._waiting_for


def test_reads_pictures_from_a_stream():
    class Stream:
        parts = [b"??\xff\xd8one", b"\xff\xd9\xff\xd8two\xff", b"\xd9\xff\xd8ha", b""]

        def read1(self, most):
            return self.parts.pop(0)

    assert list(live._pictures(Stream())) == [b"\xff\xd8one\xff\xd9", b"\xff\xd8two\xff\xd9"]


@pytest.mark.parametrize("free, on_card", [(9000, True), (3000, False)])
def test_card_in_a_game_only_with_room(free, on_card, monkeypatch):
    monkeypatch.setattr(brain, "call", lambda *a, **k: {})
    monkeypatch.setattr(load, "free_memory", lambda: free)
    him = brain.Brain.__new__(brain.Brain)
    him.usual_keep_loaded, him.uses_card, him.card_in_games, him.options = "1m", True, False, {}
    him.usual_model = him.model = "big"
    him.small_model, him.usual_threads, him.watching, him.mode, him.gaming = "small", 8, False, None, False
    monkeypatch.setattr(him, "_learn_soon", lambda: None)
    him.follow(GAMING)
    assert him.options["num_gpu"] == 0
    him.watch(True)
    assert ("num_gpu" not in him.options) is on_card and him.slow_eyes() is not on_card
    him.watch(False)
    assert him.options["num_gpu"] == 0
    him.follow(NORMAL)
    assert "num_gpu" not in him.options
