import pytest

from jarvis import apps
from jarvis.apps import load_config, read_config, with_new_settings


@pytest.fixture
def config(tmp_path):
    return tmp_path / "config.toml"


@pytest.mark.parametrize(
    "text",
    ['personality = "funny"', '[aliases]\npersonality = "funny"', '[brain]\npersonality = "funny"', '[voice]\npersonality = "funny"'],
)
def test_finds_a_setting_in_the_wrong_section(config, text):
    config.write_text(text)
    settings, unknown = read_config(config)
    assert settings["voice"] == {"personality": "funny"} and unknown == []


def test_an_alias_may_be_named_like_a_setting(config):
    config.write_text('[aliases]\ncity = "cities skylines"\n"my game" = "portal"')
    assert read_config(config) == ({"aliases": {"city": "cities skylines", "my game": "portal"}}, [])


def test_reports_settings_it_does_not_know(config):
    config.write_text('[voice]\npersonalty = "funny"')
    assert read_config(config)[1] == ["personalty"]


def test_a_mistake_while_running_keeps_the_last_settings(config):
    config.write_text("[voice]\npersonality = funny")
    with pytest.raises(RuntimeError, match="mistake"):
        load_config(config)
    config.write_text("[voice]\nvolume = 1")
    good = load_config(config)
    config.write_text("[voice]\nvolume = ")
    assert load_config(config) == good


def test_old_files_get_the_new_settings_but_keep_their_own():
    old = '# mine\n[voice]\nvolume = 0.2 # quiet\n\n[aliases]\n"music" = "vlc"\n'
    new = with_new_settings(old)
    assert "# personality = " in new and "[games]" in new and "# volume" not in new.split("END OF HOW TO")[1]
    before, after = apps.tomllib.loads(old), apps.tomllib.loads(new)
    assert {k: v for k, v in after.items() if v} == before
    assert with_new_settings(new) == new
    assert with_new_settings(apps.STARTER_CONFIG) == apps.STARTER_CONFIG


def test_instructions_are_added_once_and_explain_every_setting():
    old = "# Jarvis's settings. Remove the # in front of a line to use it, then restart Jarvis.\n\n[voice]\nname = \"Bo\"\n"
    new = with_new_settings(old)
    assert new.startswith(apps.GUIDE) and "restart Jarvis" not in new and 'name = "Bo"' in new
    assert with_new_settings(new).count("HOW TO USE") == 1
    assert apps.still_commented(new) == []


@pytest.mark.parametrize("start", [None, '[voice]\nname = "Bo"\n', "[voice]\n\n[aliases]\n# name = 1\n"])
def test_set_changes_one_setting(config, start):
    if start:
        config.write_text(start)
    for name, value in [("name", "Tony Stark"), ("name", "Tony"), ("state", "New York"), ("volume", "0.2"), ("words", "Zorchard, Bo")]:
        apps.set_setting(name, value, config)
    settings, unknown = read_config(config)
    assert settings["voice"] == {"name": "Tony", "volume": 0.2, "words": ["Zorchard", "Bo"]}
    assert settings["brain"] == {"state": "New York"} and unknown == []


def test_set_refuses_unknown_settings(config):
    with pytest.raises(RuntimeError, match="no setting"):
        apps.set_setting("nmae", "Tony", config)


def test_notices_a_forgotten_hash():
    text = apps.STARTER_CONFIG.replace('# name = "Tony"', '# name = "Bo"')
    assert apps.still_commented(text) == ["name"]
    assert apps.still_commented(apps.STARTER_CONFIG) == []


@pytest.mark.parametrize(
    ("said", "ours"),
    [("Jarvis, open your config.", True), ("Hey Jarvis, open the config file", True), ("Jarvis, show me your settings", True), ("open config", True), ("open settings", False), ("open Discord and your config", False)],
)
def test_opens_his_config_by_voice(said, ours):
    from jarvis.commands import strip_wake_word
    from jarvis.main import OPEN_CONFIG

    assert bool(OPEN_CONFIG.fullmatch(strip_wake_word(said).strip())) is ours


def test_opening_the_config_makes_it_first(tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr("jarvis.apps.open_path", opened.append)
    file = tmp_path / "new" / "config.toml"
    apps.edit_config(file)
    assert file.exists() and opened == [str(file)]
