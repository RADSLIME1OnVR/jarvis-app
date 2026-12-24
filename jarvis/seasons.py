"""The time of the year: decorations for his screen and his app, a countdown, and something to laugh about."""

import random
import re
from dataclasses import dataclass
from datetime import date, timedelta

from .apps import load_config, set_setting
from .commands import Reply
from .countdown import _easter, _nth


@dataclass(frozen=True)
class Season:
    title: str
    sign: str  # on Tenna's sign
    hello: str  # after "good morning" on the day itself, and when it is turned on by voice
    mood: str  # what the brain is told
    jokes: tuple[str, ...]


SEASONS = {
    "christmas": Season("Christmas", "HAPPY HOLIDAYS!", "Merry Christmas!", "It is Christmas time, and you are in a festive mood.", (
        "What do you call a snowman with a six pack? An abdominal snowman.", "Why was the snowman looking through the carrots? He was picking his nose.",
        "What do elves learn at school? The elf-abet.", "Why does Santa have three gardens? So he can hoe, hoe, hoe.", "What do you get if you cross a snowman and a vampire? Frostbite.",
        "Why is it so cold at Christmas? Because it's Decembrrr.", "What do reindeer say before they tell a joke? This one will sleigh you.", "Why did the ornament go to school? It wanted to get a little brighter. Then it just hung around.",
        "What does Santa use to fix his PC? A Christmas patch.", "Which side of a Christmas tree has the most needles? The outside.",
    )),
    "new year": Season("New Year", "HAPPY NEW YEAR!", "Happy New Year!", "It is the turn of the year, and you are in a party mood.", (
        "My New Year's resolution is 1920 by 1080. Same as last year.", "I was going to quit all my bad habits this year. Then I remembered nobody likes a quitter.",
        "Why should you stand on one leg at midnight? To start the year on the right foot.", "What do you call always having a date on New Year's Eve? A calendar.", "What did the old year say at midnight? My time is up.",
    )),
    "winter": Season("Winter", "STAY FROSTY, FOLKS!", "Stay warm out there.", "It is winter, and cozy inside.", (
        "What do snowmen eat for breakfast? Frosted flakes.", "How do you find Will Smith in the snow? You look for the fresh prints.", "What sits at the bottom of the cold sea and twitches? A nervous wreck.",
        "Why do birds fly south in winter? It's too far to walk.",
    )),
    "valentine": Season("Valentine's Day", "WE LOVE YOU, FOLKS!", "Happy Valentine's Day!", "It is Valentine's Day soon, and you are in a warm mood.", (
        "What did one magnet say to the other? I find you very attractive.", "What did the stamp say to the envelope? Stick with me and we'll go places.", "Why did the two routers get along? They had a great connection.",
        "What do you write in a robot's valentine? You make my circuits warm.",
    )),
    "spring": Season("Spring", "SPRING SPECIAL!", "Happy spring!", "It is spring, and everything is in bloom.", (
        "What do you call a bear caught in the rain? A drizzly bear.", "Can February march? No, but April may.", "Why are trees so carefree in spring? They re-leaf.", "What season is best for a trampoline? Spring.",
    )),
    "easter": Season("Easter", "HAPPY EASTER!", "Happy Easter!", "It is Easter time, and you are in a cheerful mood.", (
        "How does the Easter Bunny stay fit? Lots of eggs-ercise.", "What do you call a rabbit with fleas? Bugs Bunny.", "Why shouldn't you tell an egg a joke? It might crack up.", "What kind of stories do rabbits like best? The ones with a hoppy ending.",
    )),
    "summer": Season("Summer", "SUMMER RERUNS!", "Enjoy the summer!", "It is summer, and you are in a relaxed mood.", (
        "Why don't fish play basketball? They're afraid of the net.", "What do you call a dog on the beach in summer? A hot dog.", "Why did the robot go on vacation? To recharge his batteries.", "What did the ocean say to the beach? Nothing, it just waved.",
    )),
    "halloween": Season("Halloween", "FRIGHT NIGHT!", "Happy Halloween!", "It is Halloween time, and you are in a playfully spooky mood.", (
        "Why didn't the skeleton go to the dance? He had no body to go with.", "What is a ghost's favorite dessert? I scream.", "Why do ghosts make bad liars? You can see right through them.", "What room does a ghost never need? A living room.",
        "Why was the PC scared on Halloween? It had a bad boo-t.",
    )),
    "autumn": Season("Autumn", "FALL SEASON PREMIERE!", "Enjoy the fall!", "It is autumn, and cozy inside.", (
        "How do you fix a broken pumpkin? With a pumpkin patch.", "What falls but never gets hurt? The leaves. They're used to it.", "Why did the scarecrow win a prize? He was outstanding in his field.", "What do trees do at the end of fall? They log off.",
    )),
}  # fmt: skip
CALLED = {"xmas": "christmas", "holiday": "christmas", "holidays": "christmas", "valentines": "valentine", "valentine s": "valentine", "valentines day": "valentine", "valentine s day": "valentine", "new years": "new year", "new year s": "new year", "fall": "autumn", "spooky": "halloween", "thanksgiving": "autumn"}


def season_of(day: date) -> str:
    """What time of the year it is. The special days win from the seasons around them."""
    if (day.month, day.day) >= (12, 27) or (day.month, day.day) <= (1, 2):
        return "new year"
    if day.month == 12:
        return "christmas"
    if day.month == 10:
        return "halloween"
    if day.month == 2 and 8 <= day.day <= 14:
        return "valentine"
    if _easter(day.year) - timedelta(days=7) <= day <= _easter(day.year) + timedelta(days=1):
        return "easter"
    return {1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring", 6: "summer", 7: "summer", 8: "summer"}.get(day.month, "autumn")


def now(day: date | None = None) -> str:
    """The season to show, or nothing if the user doesn't want one."""
    wanted = " ".join(str(load_config().get("screen", {}).get("season", "automatic")).lower().split())
    if wanted in ("off", "false", "none"):
        return ""
    return wanted if wanted in SEASONS else season_of(day or date.today())


def _days(day: date) -> list[tuple[date, str, str]]:
    """The special days from here on: the date, its name, and what to say on it."""
    found = []
    for year in (day.year, day.year + 1):
        found += [
            (date(year, 1, 1), "New Year's Day", "Happy New Year!"), (date(year, 2, 14), "Valentine's Day", "Happy Valentine's Day!"), (_easter(year), "Easter", "Happy Easter!"),
            (date(year, 10, 31), "Halloween", "Happy Halloween!"), (_nth(year, 11, 3, 4), "Thanksgiving", "Happy Thanksgiving!"),
            (date(year, 12, 24), "Christmas Eve", "Merry Christmas Eve!"), (date(year, 12, 25), "Christmas", "Merry Christmas!"), (date(year, 12, 31), "New Year's Eve", "Happy New Year's Eve!"),
        ]  # fmt: skip
    return sorted(d for d in found if d[0] >= day)


def mood() -> str:
    """For the brain. Only around the days people celebrate."""
    name = now()
    return f"{SEASONS[name].mood} Let it show only now and then, in a word or two." if name not in ("", "winter", "spring", "summer", "autumn") else ""


def greeting(day: date | None = None) -> str:
    """ "Merry Christmas!" on the day itself, otherwise nothing."""
    day = day or date.today()
    first = _days(day)[0]
    return first[2] if first[0] == day and now(day) else ""


def countdown(day: date | None = None) -> str:
    """ "Merry Christmas Eve! Christmas is tomorrow." For the home page and the briefing, only when something is near."""
    day = day or date.today()
    if not now(day):
        return ""
    today = greeting(day)
    then, name, _ = next(d for d in _days(day) if d[0] > day and d[1] not in ("Christmas Eve", "New Year's Eve"))
    left = (then - day).days
    soon = f"{name} is tomorrow." if left == 1 else f"{left} days until {name}." if left <= 30 else ""
    return " ".join(filter(None, (today, soon)))


_NAMES = "|".join(sorted((re.escape(n) for n in [*SEASONS, *CALLED]), key=len, reverse=True))
WISH = re.compile(r"^(?:(?:merry|happy) (?:christmas(?: eve)?|xmas|holidays|new years?(?: s)?(?: eve)?|halloween|easter|valentines? ?(?:s )?(?:day)?|thanksgiving))(?: (?:to you(?: too)?|too|everyone))?$|^(?:trick or treat)$")
JOKE = re.compile(rf"^(?:(?:can you |please )?(?:tell|give)(?: me)? |say |i want |do you (?:know|have) )?(?:another |a |an |some |one more )?(?:(?P<name>{_NAMES}|seasonal|festive) )(?:joke|jokes|pun|puns)$")
MODE = re.compile(rf"^(?:turn on |switch on |start |enable |use |switch to |change (?:in)?to |go into |put on )?(?:the |your )?(?P<name>{_NAMES}|seasonal|season|festive) (?:mode|look|theme|decorations?|lights)(?: on)?$")
OFF = re.compile(rf"^(?:(?:turn|switch) off|stop|disable|take down|take off|remove|hide|no more)(?: the| your| all)?(?: (?:{_NAMES}|seasonal|season|festive))? (?:mode|look|theme|decorations?|lights|snow|hat|season|seasons)$|^(?:turn|switch) (?:the |your )?(?:{_NAMES}|seasonal|festive|decorations?|snow)(?: (?:mode|look|theme|decorations?|lights))? off$|^bah humbug$")
_told: list[str] = []


def joke(name: str) -> str:
    """One he hasn't told lately."""
    jokes = SEASONS[name].jokes
    if not (fresh := [j for j in jokes if j not in _told]):
        _told[:] = [j for j in _told if j not in jokes]
        fresh = [j for j in jokes if j != (_told[-1:] or [""])[0]]
    _told.append(random.choice(fresh))
    return _told[-1]


def handle(command: str) -> Reply | None:
    here = season_of(date.today())
    if WISH.match(command):
        return Reply(random.choice(("Boo!", "Treat, please. I run on candy and electricity.")) if command.startswith("trick") else f"{greeting() or SEASONS[now() or here].hello} {countdown().removeprefix(greeting()).strip()}".strip(), chat=True)
    if found := JOKE.match(command):
        return Reply(joke(CALLED.get(found["name"], found["name"]) if found["name"] not in ("seasonal", "festive") else now() or here), chat=True)
    if OFF.match(command):
        set_setting("season", "off")
        return Reply("OK, I took the decorations down. Say seasonal mode if you want them back.")
    if found := MODE.match(command):
        name = CALLED.get(found["name"], found["name"])
        if name in ("seasonal", "season", "festive") or name == here:
            set_setting("season", "automatic")
            return Reply(f"The decorations are up. {SEASONS[here].hello}")
        set_setting("season", name)
        return Reply(f"The decorations are up. {SEASONS[name].hello} They stay until you say seasonal mode, which follows the calendar again.")
    return None
