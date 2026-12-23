from types import SimpleNamespace

import pytest

from jarvis import usage
from jarvis.commands import is_question


def test_adds_up_programs_with_the_same_name():
    before = {1: ("game", 10.0), 2: ("ollama", 1.0)}
    after = {1: ("game", 20.0), 2: ("ollama", 1.0), 3: ("game", 10.0)}
    assert usage.busiest(before, after, 10, 4) == {"game": 50.0, "ollama": 0.0}


@pytest.mark.parametrize(
    "apps, words",
    [("7, 3800\n", "on your graphics card"), ("7, 200\n", "processor"), ("8, 5000\n", "processor"), ("", "processor"), (OSError, "can't tell")],
)
def test_asks_the_driver_where_the_brain_runs(monkeypatch, apps, words):
    def run(command, **options):
        if apps is OSError:
            raise OSError
        return SimpleNamespace(stdout=apps)

    monkeypatch.setattr(usage.subprocess, "run", run)
    monkeypatch.setattr(usage, "cpu_times", lambda: {7: ("ollama", 1.0), 8: ("game", 1.0)})
    monkeypatch.setattr(usage, "call", lambda path, timeout: {"models": [{}]})
    assert words in usage.brain()


def test_only_questions_are_answered_out_loud_while_gaming():
    assert is_question("Jarvis, what's the weather?") and is_question("Hey Jarvis, what can you do?")
    assert not is_question("Jarvis, open Discord") and not is_question("Jarvis, play Monika")
