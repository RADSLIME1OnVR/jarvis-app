import time
from datetime import datetime

import pytest

from jarvis import briefing, timers, web

REPORT = "Weather in Seattle, Washington:\nNow 41 degrees, feels like 36, cloudy, wind 5 mph.\nToday: rain, high 45, low 33, chance of rain or snow 60%.\nTomorrow: clear, high 50, low 35, chance of rain or snow 0%."


def game(title, price=0, percent=0, start="2026-01-01T16:00:00.000Z", end="2099-01-08T16:00:00.000Z"):
    offer = {"startDate": start, "endDate": end, "discountSetting": {"discountPercentage": percent}}
    return {"title": title, "price": {"totalPrice": {"discountPrice": price}}, "promotions": {"promotionalOffers": [{"promotionalOffers": [offer]}]}}


@pytest.fixture(autouse=True)
def pretend(monkeypatch):
    games = [game("Castle Run"), game("Only cheaper", price=500, percent=50), game("Next week", start="2098-01-01T16:00:00.000Z"), {"title": "No offer", "promotions": None}]
    monkeypatch.setattr(web, "_get", lambda url, **query: {"data": {"Catalog": {"searchStore": {"elements": games}}}})
    monkeypatch.setattr(web, "weather", lambda city: REPORT)
    monkeypatch.setattr(briefing, "load_config", lambda: {"brain": {"city": "Seattle"}})
    monkeypatch.setattr(timers, "load", lambda: [])
    monkeypatch.setattr(briefing, "_greeted", "")


def test_brief_me():
    said = briefing.handle_briefing("Jarvis, brief me", "Tony").text
    assert "Tony." in said and time.strftime("%A") in said
    assert "It's 41 degrees and cloudy, with a high of 45. There's a 60 percent chance of rain or snow." in said
    assert "You have no reminders today." in said and "Castle Run." in said
    assert "cheaper" not in said and "Next week" not in said


@pytest.mark.parametrize("text", ["give me my daily briefing", "What's my day look like?", "what's happening today", "morning briefing please", "How does my day look?"])
def test_ways_to_ask(text):
    assert briefing.handle_briefing(f"Jarvis, {text}")


@pytest.mark.parametrize("text", ["What games are free on Epic?", "any free games this week", "what are the free Epic games", "free games"])
def test_free_games(text):
    assert briefing.handle_briefing(f"Jarvis, {text}").text.startswith("Free at Epic, until ")


@pytest.mark.parametrize("text", ["open free games folder", "good evening", "what's happening in Paris", "search for free games on Steam"])
def test_leaves_the_rest_alone(text):
    assert briefing.handle_briefing(f"Jarvis, {text}") is None


def test_good_morning_only_once_a_day(monkeypatch):
    morning = time.struct_time((2026, 1, 5, 8, 0, 0, 0, 5, 0))
    monkeypatch.setattr(briefing.time, "localtime", lambda *a: morning)
    assert "degrees" in briefing.handle_briefing("Jarvis, good morning").text
    assert briefing.handle_briefing("Jarvis, good morning") is None


def test_works_without_internet_or_city(monkeypatch):
    def broken(*a, **k):
        raise web.Offline("no")

    monkeypatch.setattr(web, "weather", broken)
    monkeypatch.setattr(web, "_get", broken)
    said = briefing.handle_briefing("brief me").text
    assert "couldn't get the weather" in said and "Epic" not in said
    monkeypatch.setattr(briefing, "load_config", lambda: {})
    assert "fill in your city" in briefing.handle_briefing("brief me").text


def test_todays_reminders(monkeypatch):
    now = datetime(2026, 1, 5, 8, 0)
    at = lambda d, h: datetime(2026, 1, d, h).timestamp()  # noqa: E731
    monkeypatch.setattr(timers, "load", lambda: [{"kind": k, "at": at(d, h), "name": n} for k, d, h, n in (("reminder", 5, 17, "call Robin"), ("alarm", 5, 15, ""), ("reminder", 6, 9, "homework"), ("timer", 5, 9, "pizza"))])
    said = briefing._plans(now)
    assert said.startswith("Today: an alarm at 3") and "call Robin at 5" in said and "homework" not in said and "pizza" not in said
