"""Let chance decide: a coin, dice, a number, one of several things, or which game to play."""

import random
import re

from . import games
from .apps import load_config, normalize
from .commands import Reply
from .timers import _number

COIN = re.compile(r"^(?:please )?(?:flip|toss|throw) (?:a|the) coin$|^heads or tails$|^coin (?:flip|toss)$")
DICE = re.compile(r"^(?:please )?(?:roll|throw) (?:(?P<count>an?|the|\d+|two|three|four|five|six) )?(?:(?:(?P<sides>\d+|twenty|twelve|ten|eight|four) sided )?(?:dice|die)|d ?(?P<d>\d+))$")
NUMBER = re.compile(r"^(?:pick|choose|give me|think of|say) (?:a |any )?(?:random )?number(?: (?:between|from) (?P<low>.+?) (?:and|to) (?P<high>.+))?$|^random number$")
ONE_OF = re.compile(r"^(?:please )?(?:pick|choose|decide)(?: one)?(?: for me)?(?: between| from|:)? (?P<things>.+\bor\b.+|(?:between )?.+,.+|(?<=between ).+\band\b.+)$", re.IGNORECASE)
PLAY = re.compile(r"^(?:what|which) (?:game )?should i play(?: (?:now|today|tonight|next))?$|^(?:pick|choose|suggest|recommend)(?: me)? (?:a|some) (?:random )?(?:steam )?games?(?: for me)?(?: to play)?$|^i (?:do not|don t|dont) know what to play$|^surprise me with a game$")


def _game() -> Reply:
    from .playtime import _spoken, minutes_played
    from .steam import installed_games

    ignored = {normalize(str(g)) for g in [*games.ALWAYS_IGNORE, *load_config().get("games", {}).get("ignore", [])]}
    owned = {name: number for name, number in installed_games().items() if normalize(name) not in ignored}
    if not owned:
        return Reply("I don't see any installed Steam games to pick from.", chat=True)
    played = minutes_played()
    lately = {name: played.get(number, (0, 0)) for name, number in owned.items()}
    # Rather something that was left alone for a while.
    rested = [n for n, times in lately.items() if times[1] == 0] or list(owned)
    name = random.choice(rested)
    total = lately[name][0]
    why = f"You have played it for {_spoken(total)}, but not lately." if total and not lately[name][1] else "You haven't really tried it yet." if not total else "It's always a good one."
    return Reply(f"How about {name}? {why} Say open {name} to start it.", chat=True)


def handle(command: str, said: str) -> Reply | None:
    if COIN.match(command):
        return Reply(random.choice(("Heads.", "Tails.")), chat=True)
    if found := DICE.match(command):
        count = 1 if (found["count"] or "a") in ("a", "an", "the") else int(_number(found["count"]) or 1)
        sides = int(_number(found["sides"] or found["d"] or "6") or 6)
        if not (1 <= count <= 20 and 2 <= sides <= 1000):
            return Reply("I can roll up to twenty dice.", chat=True)
        rolled = [random.randint(1, sides) for _ in range(count)]
        return Reply(f"{rolled[0]}." if count == 1 else f"{', '.join(map(str, rolled))}. That's {sum(rolled)} together.", chat=True)
    if found := NUMBER.match(command):
        low, high = (_number(found["low"]), _number(found["high"])) if found["low"] else (1, 100)
        if low is None or high is None:
            return None
        return Reply(f"{random.randint(int(min(low, high)), int(max(low, high)))}.", chat=True)
    if PLAY.match(command):
        return _game()
    if found := ONE_OF.match(said):
        things = [t.strip() for t in re.split(r"\s*,\s*(?:or |and )?| or | and ", re.sub(r"^(?:between|from) ", "", found["things"], flags=re.IGNORECASE)) if t.strip()]
        if len(things) > 1:
            pick = random.choice(things)
            return Reply(f"{pick[:1].upper() + pick[1:]}.", chat=True)
    return None
