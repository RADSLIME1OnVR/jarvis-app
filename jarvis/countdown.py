"""How many days until something, and which day of the week a date is."""

import re
from datetime import date, timedelta

from .commands import Reply
from .timers import DAYS, _number

MONTHS = "january february march april may june july august september october november december".split()
_MONTH = "|".join(MONTHS)
UNTIL = re.compile(r"^(?:how (?:many (?P<unit>days|weeks|sleeps)|long|much longer)(?: (?:is it|are there|is there|left|do i have))* (?:until|till|til|to|before)|countdown (?:to|until)|when is) (?:it s |its |it is )?(?:the )?(?P<what>.+)$")
WHICH = re.compile(r"^(?:what|which) (?:day|weekday|day of the week) (?:is|was|will|does)(?: be)? (?:the )?(?P<what>.+?)(?: (?:on|be|fall on|this year))*$")
DATE = re.compile(rf"^(?:(?P<month>{_MONTH}) (?:the )?(?P<day>\d{{1,2}}(?:st|nd|rd|th)?|[a-z ]+?)|(?P<day2>\d{{1,2}}(?:st|nd|rd|th)?|[a-z ]+?) (?:of )?(?P<month2>{_MONTH}))(?: (?P<year>\d{{4}}))?$")
ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10, "eleventh": 11, "twelfth": 12, "twentieth": 20, "thirtieth": 30}


def _easter(year: int) -> date:
    a, b, c = year % 19, year // 100, year % 100
    d = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    e = (32 + 2 * (b % 4) + 2 * (c // 4) - d - c % 4) % 7
    f = d + e - 7 * ((a + 11 * d + 22 * e) // 451) + 114
    return date(year, f // 31, f % 31 + 1)


def _nth(year: int, month: int, weekday: int, count: int) -> date:
    first = date(year, month, 1)
    return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (count - 1))


HOLIDAYS = {
    "christmas": lambda y: date(y, 12, 25), "christmas day": lambda y: date(y, 12, 25), "christmas eve": lambda y: date(y, 12, 24),
    "new year": lambda y: date(y, 1, 1), "new years": lambda y: date(y, 1, 1), "new year s": lambda y: date(y, 1, 1), "new years day": lambda y: date(y, 1, 1), "new year s day": lambda y: date(y, 1, 1),
    "new years eve": lambda y: date(y, 12, 31), "new year s eve": lambda y: date(y, 12, 31), "halloween": lambda y: date(y, 10, 31),
    "valentines day": lambda y: date(y, 2, 14), "valentine s day": lambda y: date(y, 2, 14), "st patricks day": lambda y: date(y, 3, 17), "april fools": lambda y: date(y, 4, 1), "april fools day": lambda y: date(y, 4, 1),
    "easter": _easter, "thanksgiving": lambda y: _nth(y, 11, 3, 4), "black friday": lambda y: _nth(y, 11, 3, 4) + timedelta(days=1),
    "mothers day": lambda y: _nth(y, 5, 6, 2), "mother s day": lambda y: _nth(y, 5, 6, 2), "fathers day": lambda y: _nth(y, 6, 6, 3), "father s day": lambda y: _nth(y, 6, 6, 3),
}  # fmt: skip
NICE = {"new year": "New Year", "new years": "New Year's Day", "new year s": "New Year's Day"}


def _find(what: str, today: date) -> date | None:
    """The next time this comes around."""
    what = re.sub(r"^(?:my |the |next |on )|(?: this year| again)$", "", what.strip())
    if made := HOLIDAYS.get(what):
        return next(d for d in (made(today.year), made(today.year + 1)) if d >= today)
    if what in DAYS:
        return today + timedelta(days=(DAYS.index(what) - today.weekday()) % 7 or 7)
    if what in ("weekend", "the weekend"):
        return today + timedelta(days=(5 - today.weekday()) % 7)
    if not (found := DATE.match(what)):
        return None
    spoken = re.sub(r"(?<=\d)(?:st|nd|rd|th)$", "", found["day"] or found["day2"])
    parts = spoken.split()
    day = int(spoken) if spoken.isdigit() else ORDINALS.get(spoken) or (ORDINALS.get(parts[-1], 0) + int(_number(parts[0]) or 0) if len(parts) == 2 else _number(spoken))
    month = MONTHS.index(found["month"] or found["month2"]) + 1
    try:
        if found["year"]:
            return date(int(found["year"]), month, int(day or 0))
        years = (today.year, today.year + 1) if (month, day) != (2, 29) else range(today.year, today.year + 9)
        for year in years:
            try:
                if (then := date(year, month, int(day or 0))) >= today:
                    return then
            except ValueError:
                if (month, day) != (2, 29):
                    return None
    except ValueError:
        return None
    return None


def _name(what: str, then: date) -> str:
    if found := DATE.match(what):
        return f"{MONTHS[then.month - 1].capitalize()} {then.day}{f', {then.year}' if found['year'] else ''}"
    return NICE.get(what) or re.sub(r" s\b", "'s", what).title().replace("'S", "'s").replace("Of ", "of ")


def handle(command: str, said: str, today: date | None = None) -> Reply | None:
    today = today or date.today()
    if found := UNTIL.match(command):
        what = re.sub(r"^(?:my|the) ", "", found["what"])
        if not (then := _find(what, today)):
            return None
        days = (then - today).days
        name = _name(what, then)
        if days < 0:
            return Reply(f"{name} was {-days} days ago.", chat=True)
        if days < 2:
            return Reply(f"{name} is {('today', 'tomorrow')[days]}!", chat=True)
        weeks = f", or {days // 7} week{'s' * (days >= 14)}{f' and {days % 7} day' + 's' * (days % 7 != 1) if days % 7 else ''}" if days > 13 else ""
        return Reply(f"{days} days{weeks} until {name}. That's a {then.strftime('%A')}.", chat=True)
    if (found := WHICH.match(command)) and (then := _find(found["what"], today)) and found["what"] not in DAYS:
        verb = "was" if then < today else "is"
        return Reply(f"{_name(found['what'], then)} {verb} a {then.strftime('%A')}.", chat=True)
    return None
