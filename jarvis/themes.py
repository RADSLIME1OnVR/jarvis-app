"""What belongs to each theme besides its look: who he is, how he sounds and what the user can call him."""

import re
from dataclasses import dataclass, replace

from . import screen
from .apps import load_config, set_setting
from .personality import CLASSIC, TENNA, ULTRON, Personality, from_config
from .voice import USUAL


@dataclass(frozen=True)
class Theme:
    title: str
    personality: Personality
    setting: str  # where the user's own choice of personality is kept
    voice: str
    hello: str
    acts_like: str  # shown to the user


THEMES = {
    "tenna": Theme("Tenna", TENNA, "tenna_personality", "blips", TENNA.hello, "Tenna from Deltarune"),
    "jarvis": Theme("Jarvis", CLASSIC, "personality", USUAL, "Jarvis, at your service.", "Jarvis from Iron Man"),
    "ultron": Theme("Ultron", ULTRON, "ultron_personality", "ultron", ULTRON.hello, "Ultron from the Avengers"),
}
OWN_VOICES = {t.voice for t in THEMES.values()} - {USUAL}


def current() -> str:
    return screen.theme_on(load_config().get("screen", {}))


def become(name: str) -> None:
    """The whole theme: his look, his voice and his character."""
    set_setting("theme", name)
    set_setting("animated", "true")
    # Jarvis keeps a voice that the user picked, but never talks like one of the others.
    if name != "jarvis" or str(load_config().get("voice", {}).get("voice", USUAL)).lower() in OWN_VOICES:
        set_setting("voice", THEMES[name].voice)


def in_theme(personality: Personality, name: str) -> Personality:
    """He stays who he is in the theme, also when he is funny or serious. His usual self there is never the butler."""
    own = THEMES[name].personality
    if name == "jarvis":
        return personality
    return own if personality in (CLASSIC, own) else replace(personality, who=own.who)


def usual_personality() -> Personality:
    """Every theme has its own, until the user picks something else for one of them."""
    config = load_config()
    look, voice, name = config.get("screen", {}), config.get("voice", {}), current()
    chosen = voice.get(THEMES[name].setting)
    if name == "tenna" and not chosen and look.get("character") is False:  # how earlier versions turned his character off
        chosen = voice.get("personality")
    return in_theme(from_config(chosen or THEMES[name].personality.name), name)


def remember_personality(wanted: Personality) -> None:
    """Keep it for the theme that is on. The others keep their own."""
    name = current()
    setting = THEMES[name].setting
    if wanted.name == "custom" or from_config(load_config().get("voice", {}).get(setting)).name == "custom":
        return  # what the user wrote himself is never replaced by a spoken "be funny"
    others = [t.personality.name for n, t in THEMES.items() if n != name]
    if wanted.name in others and wanted.name != "classic":  # Jarvis can play Tenna for a while, but stays Jarvis
        return
    set_setting(setting, wanted.name)


def as_called(text: str, name: str) -> str:
    """What was heard, with the name that the user really said."""
    return re.sub(r"\bjarvis\b", name, text, count=1, flags=re.IGNORECASE) if name else text
