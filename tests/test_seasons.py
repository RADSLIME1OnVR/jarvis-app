from datetime import date

import pytest

from jarvis import seasons


@pytest.mark.parametrize("day, wanted", [(date(2026, 12, 24), "christmas"), (date(2026, 12, 25), "christmas"), (date(2027, 1, 1), "new year"), (date(2027, 10, 31), "halloween"), (date(2027, 7, 15), "summer")])
def test_season_of_the_day(day, wanted):
    assert seasons.season_of(day) == wanted


def test_every_day_has_a_known_season():
    for number in range(date(2026, 1, 1).toordinal(), date(2028, 1, 1).toordinal()):
        found = seasons.season_of(date.fromordinal(number))
        assert not found or found in seasons.SEASONS


def test_the_setting_decides(monkeypatch):
    setting = {}
    monkeypatch.setattr(seasons, "load_config", lambda: {"screen": setting})
    assert seasons.now(date(2026, 12, 24)) == "christmas"
    setting["season"] = "off"
    assert not seasons.now(date(2026, 12, 24))
    setting["season"] = "halloween"
    assert seasons.now(date(2026, 12, 24)) == "halloween" and seasons.joke("halloween")
