"""What's new in an installed Steam game, from the announcements its makers post on Steam."""

import difflib
import re
from datetime import datetime

from . import games, web
from .apps import NUMBERS, normalize
from .commands import Reply
from .steam import installed_games

ASKED = re.compile(r"^(?:what(?: is|s| s)? (?:new|happening|changed) (?:in|with)|(?:any |what(?: is|s| s) the |tell me the |the )?(?:latest |new )?(?:news|update|updates|patch notes) (?:about|for|on|in|of)|(?:did|has) (?P<did>.+?) (?:get|got|have|had)(?: an?| any)?(?: new)? updates?|when was the last update (?:of|for|to)) ?(?P<game>.+)?$")
NEWS = "https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/"


def _plain(text: str) -> str:
    text = re.sub(r"\[(?:img|previewyoutube|video)[^\]]*\].*?\[/\w+\]|\{STEAM_\w+\}\S*|https?://\S+", " ", text, flags=re.DOTALL)
    text = re.sub(r"<[^>]+>|\[/?[^\]]+\]", " ", text)
    return " ".join(text.split())


def handle(command: str, said: str, brain) -> Reply | None:
    if not (found := ASKED.match(command)) or not (name := found["did"] or found["game"]):
        return None
    name = re.sub(r"^(?:the game )| (?:on steam|lately|recently)$", "", name)
    if name in ("this game", "this", "it", "the game") and games.now():
        name = normalize(games.now())
    name = " ".join(NUMBERS.get(w, w) for w in name.split())
    installed = {normalize(n): (n, number) for n, number in installed_games().items()}
    partial = sorted((n for n in installed if f" {name} " in f" {n} "), key=len)
    close = partial or difflib.get_close_matches(name, installed, n=1, cutoff=0.8)
    if not close:
        return None  # not a game on this PC, so the brain may look it up
    title, number = installed[close[0]]
    try:
        items = web._get(NEWS, appid=number, count=1, maxlength=2500, feeds="steam_community_announcements", format="json")["appnews"]["newsitems"]
    except (web.Offline, KeyError, TypeError):
        return Reply("Steam didn't answer.", chat=True)
    if not items:
        return Reply(f"The makers of {title} haven't posted any news on Steam.", chat=True)
    when = datetime.fromtimestamp(items[0]["date"])
    day = f"{when.strftime('%B')} {when.day}{f', {when.year}' if when.year != datetime.now().year else ''}"
    first = f"The latest from {title} is from {day}: {_plain(items[0]['title'])}."
    text = _plain(items[0].get("contents", ""))
    if not brain or len(text) < 80:
        return Reply(first, chat=True)
    from .brain import NoBrain

    try:
        more = brain.work_on("What changes in the game, or what do they announce? Answer in two short sentences, only from the text.", text, f"This is an announcement from the makers of {title}.")
    except NoBrain:
        return Reply(first, chat=True)
    return Reply(f"{first} {more}", chat=True)
