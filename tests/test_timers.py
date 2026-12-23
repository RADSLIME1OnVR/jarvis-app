import time
from datetime import datetime, timedelta

import pytest

from jarvis import main, timers

NOW = datetime(2026, 12, 23, 14, 9)  # a Wednesday


def say(text):
    reply = timers.handle_timers(f"Jarvis, {text}")
    return reply and reply.text


@pytest.mark.parametrize(("words", "seconds"), [
    ("5 minutes", 300), ("five minutes", 300), ("an hour and a half", 5400), ("half an hour", 1800), ("a minute", 60), ("twenty five minutes", 1500), ("two and a half minutes", 150),
    ("1 hour and 20 minutes", 4800), ("1 hour 20 minutes", 4800), ("90 seconds", 90), ("1 5 hours", 5400), ("a quarter of an hour", 900), ("5 minute", 300), ("like ten minutes", 600),
    ("minutes", None), ("5", None), ("pizza", None), ("five more songs", None), ("5 minutes of fame", None),
])  # fmt: skip
def test_duration(words, seconds):
    assert timers.duration(words) == seconds


@pytest.mark.parametrize(("words", "day", "clock"), [
    ("in ten minutes", 23, "14:19"), ("at 7 30 pm", 23, "19:30"), ("at 7", 23, "19:00"), ("at 2", 24, "02:00"), ("at 2 30", 23, "14:30"), ("7 a m", 24, "07:00"), ("tomorrow at 8", 24, "08:00"),
    ("tomorrow at 3", 24, "15:00"), ("tomorrow", 24, "09:00"), ("tomorrow morning at 6 15", 24, "06:15"), ("tonight at 9", 23, "21:00"), ("tonight", 23, "20:00"), ("at noon", 24, "12:00"), ("at midnight", 24, "00:00"),
    ("at half past seven", 23, "19:30"), ("at quarter to 8", 23, "19:45"), ("on friday at 5 pm", 25, "17:00"), ("friday", 25, "09:00"), ("at 18 30", 23, "18:30"), ("at seven oh five", 23, "19:05"),
    ("at 12 30 am", 24, "00:30"), ("at 12 pm", 24, "12:00"), ("at 5 o clock", 23, "17:00"), ("at 6 in the morning", 24, "06:00"), ("wednesday at 1 pm", 30, "13:00"),
])  # fmt: skip
def test_when(words, day, clock):
    moment, repeat = timers.when(words, NOW)
    assert (moment.day, moment.strftime("%H:%M"), repeat) == (day, clock, "")


@pytest.mark.parametrize("words", ["at 25", "at 7 75", "at the store", "pizza", "in the kitchen", "at 14 pm", "for a while"])
def test_not_a_time(words):
    assert timers.when(words, NOW) is None


def test_repeats():
    assert timers.when("every day at 7", NOW) == (datetime(2026, 12, 24, 7), "day")
    assert timers.when("every weekday at 7 am", datetime(2026, 12, 25, 14)) == (datetime(2026, 12, 28, 7), "weekday")
    assert timers.when("every friday at 5 pm", NOW) == (datetime(2026, 12, 25, 17), "friday")


@pytest.mark.parametrize(("text", "answer", "name"), [
    ("set a timer for 5 minutes", "Timer set for 5 minutes.", ""), ("set a 10 minute timer.", "Timer set for 10 minutes.", ""), ("can you start a pizza timer for 12 minutes please?", "Pizza timer set for 12 minutes.", "pizza"),
    ("set a timer for ten minutes for the pasta", "Pasta timer set for 10 minutes.", "pasta"), ("timer for an hour and a half", "Timer set for 1 hour and 30 minutes.", ""), ("5 minute timer", "Timer set for 5 minutes.", ""),
    ("set an hour timer", "Timer set for 1 hour.", ""),
])  # fmt: skip
def test_timer(text, answer, name):
    assert say(text) == answer
    assert [t["name"] for t in timers.load()] == [name] and timers.is_complete(text)


@pytest.mark.parametrize(("text", "name"), [
    ("remind me in 10 minutes to check the pizza", "check the pizza"), ("remind me to text Oscar at 5 pm", "text Oscar"), ("Remind me to go to bed in an hour.", "go to bed"),
    ("remind me tomorrow at 8 about the test", "the test"), ("remind me at 6 to go to the store at the mall", "go to the store at the mall"), ("remind me in 5 minutes", ""), ("set a reminder to feed the cat tonight", "feed the cat"),
])  # fmt: skip
def test_reminder(text, name):
    assert say(text).startswith("I'll remind you ")
    assert [(t["kind"], t["name"]) for t in timers.load()] == [("reminder", name)]


def test_alarm():
    assert say("wake me up at 7 am").startswith("Alarm set ") and say("set an alarm for 6:30 tomorrow").endswith("tomorrow at 6:30 AM.")
    assert say("set an alarm every day at 8 am") == "Alarm set every day at 8:00 AM."
    assert "an alarm every day at 8:00 AM" in say("what alarms do I have?")
    assert say("cancel all alarms") == "I cancelled all 3 alarms." and timers.load() == []


def test_asks_for_what_is_missing():
    assert say("set a timer") == "For how long?" and say("five minutes") == "Timer set for 5 minutes."
    assert say("five minutes") is None  # the question is over
    assert say("remind me to call Robin") == "When?" and say("at 5 pm").endswith("at 5:00 PM: call Robin.")


def test_check_add_and_cancel():
    say("set a pizza timer for 10 minutes")
    say("set a timer for 5 minutes")
    assert "left on your pizza timer" in say("how much time is left on the pizza timer?")
    assert "left on your 5 minute timer" in say("how long is left on my timer")
    assert "2 timers" in say("stop the timer") and len(timers.load()) == 2
    assert say("add 5 minutes to the pizza timer").startswith("Added 5 minutes. 15 minutes left")
    assert say("cancel the 5 minute timer") == "I cancelled your 5 minute timer."
    assert say("cancel the timer") == "I cancelled your pizza timer." and say("cancel the timer") == "You have no timer."


@pytest.mark.parametrize("text", [
    "what time is it", "open the timer app", "how long have i been playing", "set the volume to 50", "stop the music", "how long is the great wall", "how much is a car", "remember that my alarm is loud",
    "remind me who won", "what is a timer", "five minutes", "play wake me up by avicii", "how much time do i have in terraria", "add milk to my list", "wake me up inside", "search youtube for 5 minute timer",
])  # fmt: skip
def test_other_commands_are_left_alone(text):
    assert say(text) is None


def test_due_and_late(monkeypatch):
    timers._add("timer", time.time() - 1, "tea", 60)
    timers._add("reminder", time.time() - 7200, "homework")
    timers._add("alarm", (datetime.now() - timedelta(minutes=1)).timestamp(), repeat="day")
    timers._add("timer", time.time() + 60, "", 60)
    words = [timers._words(t, late) for t, late in timers.due()]
    assert words[0].startswith("Reminder: homework. This was for ") and words[1].endswith("Your alarm.") and words[2] == "Your tea timer is done."
    left = timers.load()
    assert [t["kind"] for t in left] == ["timer", "alarm"] and left[1]["at"] > time.time() + 80_000
    assert timers.due() == []


def test_watching_rings_soon():
    told = []
    timers.watch(lambda kind, words: told.append(words), going=lambda: not told)
    timers._add("timer", time.time() + 0.2, "", 1)
    end = time.time() + 3
    while not told and time.time() < end:
        time.sleep(0.02)
    assert told == ["Your 1 second timer is done."] and timers.load() == []


def test_a_broken_file_and_the_sound():
    timers.FILE.write_text("{oops")
    assert timers.load() == [] and say("set a timer for 5 minutes")
    assert len(timers.chime(0.3, 2)) == 2 * int(timers.RATE * 3.2)


def test_saying_his_name_stops_the_bell(monkeypatch):
    class Program:
        going = True

        def poll(self):
            return None if self.going else 0

        def terminate(self):
            self.going = False

        def communicate(self, sound):
            pass

    monkeypatch.setattr(timers, "WINDOWS", False)
    monkeypatch.setattr(timers.subprocess, "Popen", lambda *a, **k: Program())
    timers.bell.ring(0.3, 1)
    assert timers.bell.ringing() and timers.bell.stop() and timers.bell.stopped and not timers.bell.ringing()
    assert not timers.bell.stop()


def test_reached_from_a_spoken_command():
    assert main.respond("Jarvis, set a timer for 5 minutes.", None).text == "Timer set for 5 minutes."
