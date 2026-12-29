"""What the settings pages show. Everything here is a setting in the config file, which nobody has to open anymore."""

from dataclasses import asdict, dataclass, field

from ..apps import load_config, starter_lines
from ..brain import KEEP_LOADED
from ..focusing import CLOSES
from ..modes import MODES
from ..personality import PRESETS
from ..screen import BIGGEST, PLACES, SMALLEST, SPOT
from ..seasons import SEASONS
from ..themes import THEMES, current
from ..voice import DEFAULT, DEFAULT_VOLUME, KINDS


@dataclass(frozen=True)
class Setting:
    name: str
    label: str
    help: str = ""
    kind: str = "switch"  # or "choice", "slider", "text", "long" (several lines) or "list" (with commas)
    usual: object = True
    choices: tuple[tuple[str, str], ...] = field(default=())  # value, label
    low: float = 0.0  # the ends of a slider
    high: float = 1.0
    other: bool = False  # whether the user can also type something that isn't in the choices


OTHERS = tuple((p, p.capitalize()) for p in PRESETS if p not in ("classic", "tenna", "ultron"))
PAGES: dict[str, list[Setting]] = {
    "Themes": [
        Setting("blips", "Talking sounds in the Tenna theme"),
    ],
    "Look": [
        Setting("animated", "Show him on the screen", "The panel that pops up while he listens and answers.", usual=False),
        Setting("popups", "How often he pops up", "Less: only for answers, questions and problems, and not while he listens or for things like opening an app.", "choice", "less", (("always", "Every time"), ("less", "Less"), ("rarely", "Only questions and alerts"), ("never", "Never"))),
        Setting("place", "Where he appears", "Pick one, or drag him to any spot in the picture above.", "choice", "bottom", tuple((p, p.capitalize()) for p in PLACES)),
        Setting("size", "How big he is", "", "slider", 1.0, low=SMALLEST, high=BIGGEST),
        Setting("season", "Seasonal decorations", "On his screen, on the home page and in his mood. They follow the calendar, or pick one that stays.", "choice", "automatic", (("automatic", "Follow the calendar"), *((n, s.title) for n, s in SEASONS.items()), ("off", "Off"))),
        Setting("animated_in_games", "Show him in games too", "Uses a little of the graphics card.", usual=False),
    ],
    "Voice": [
        Setting("voice", "Voice", "A new voice is downloaded the first time.", "choice", DEFAULT, tuple((n, f"{n.capitalize()}: {k.about}") for n, k in KINDS.items())),
        Setting("volume", "Volume", kind="slider", usual=DEFAULT_VOLUME),
        Setting("robotic", "Robot effect", "Every voice has its own amount until you move this.", "slider", 0.5),
        Setting("speak", "When he talks", kind="choice", usual="sometimes", choices=(("sometimes", "When there is something to tell"), ("always", "Always, also after typing"), ("never", "Never"))),
        Setting("conversation", "Keep listening after an answer", "So you can reply without saying his name."),
        Setting("strict_name", "Only his real name wakes him", "Words that only sound like it, such as \"drawers\" or \"Travis\", are ignored. Turn it off if he often misses you."),
        Setting("name_last", "Let me say his name last", "\"Open Discord, Jarvis\" works too. For this he checks every sentence for his name, only on this PC, and saves none of them. In games, say his name first."),
        Setting("wait", "When you pause while talking", "If he cuts you off, let him wait longer. Quick answers sooner.", "choice", "normal", (("quick", "He answers quickly"), ("normal", "He waits a moment"), ("patient", "He waits longer"))),
        Setting("sick_voice", "Sick voice", "For a cold or a hoarse voice. He waits longer, listens twice when something makes no sense, and asks \"did you mean ...?\" You can also say \"I'm sick\" and \"I'm better\".", usual=False),
        Setting("words", "Unusual names he should recognize", "Put commas between them.", "list", ()),
    ],
    "Personality": [
        Setting("personality", "Jarvis's personality", "Pick one, or describe your own: a tired pirate.", "choice", "classic", (("classic", "Jarvis from Iron Man"), *OTHERS), other=True),
        Setting("tenna_personality", "Tenna's personality", "Pick one, or describe your own: a tired pirate.", "choice", "tenna", (("tenna", "Tenna from Deltarune"), *OTHERS), other=True),
        Setting("ultron_personality", "Ultron's personality", "Pick one, or describe your own: a tired pirate.", "choice", "ultron", (("ultron", "Ultron from the Avengers"), *OTHERS), other=True),
        Setting("name", "What he calls you", kind="text", usual=""),
        Setting("instructions", "Instructions for him", "Added to the ones that come with the theme. Anything he should know about you, or how he should answer.", "long", ""),
        Setting("asks_back", "Ask me things back", "Now and then in a chat, like a friend would. Never for commands or in games."),
        Setting("briefing", "Morning briefing", "After your first \"good morning\": the weather, today's reminders and free games. \"Brief me\" always works."),
        Setting("free_games", "Free Epic games in the briefing"),
        Setting("ending", "Say this after every answer", kind="text", usual=""),
        Setting("casual_ending", "Make the ending casual", "He works it into what he just said, a bit different each time. Off means word for word."),
    ],
    "Brain": [
        Setting("library", "Folders he may search", "For questions like \"what do my notes say about castles?\" Put commas between them. For example ~/Documents/Notes.", "list", ()),
        Setting("gentle", "Hold back when the PC is busy", "If something else already uses most of it, he thinks more slowly instead of getting in the way."),
        Setting("graphics_card", "Use the graphics card", "Lets the brain use it. Without it, answers take longer."),
        Setting("graphics_card_in_games", "Use the graphics card in games too", "Quicker answers in gaming mode, but your game may stutter while he thinks.", usual=False),
        Setting("learn", "Learn from chats", "He picks up what you mention, right after you say it. It stays on this PC."),
        Setting("internet", "Use the internet", "For questions about new things, and the weather."),
        Setting("sight", "Look at the screen", "Only when you ask about it."),
        Setting("city", "Your city", "For the weather.", "text", ""),
        Setting("state", "Your state or country", "In case other places have the same name.", "text", ""),
        Setting("keep_loaded", "Keep the brain ready for", "Longer means faster answers, but it holds on to memory.", "choice", KEEP_LOADED, (("1m", "1 minute"), ("5m", "5 minutes"), ("10m", "10 minutes"), ("30m", "30 minutes"))),
    ],
    "Routines": [
        Setting("show_spotify", "Show Spotify when he plays something", "Off: the music starts, and Spotify stays out of your way. \"Open Spotify\" still shows it.", usual=False),
        Setting("hands", "Let him click and fill in boxes", "For \"click Save\" or \"type castle in the search box\". He asks before anything that sends, pays, deletes or agrees, and never fills in passwords."),
        Setting("focus_closes", "Apps to close in focus mode", "For \"focus for 30 minutes\". Put commas between them. Leave it empty to close nothing. Epic is also Heroic on Linux.", "list", CLOSES),
        Setting("plugins", "Use my own plugins", "Small Python programs that add commands. They can do anything on your PC that you can, so only use ones you wrote or trust.", usual=False),
    ],
    "Games": [
        Setting("automatic", "Turn on gaming mode when a game starts", "Knows Minecraft and games from Steam, Heroic (Epic, GOG, Amazon) and Lutris."),
        Setting("mode", "Start in", kind="choice", usual="normal", choices=tuple((m, f"{m.capitalize()} mode") for m in MODES)),
        Setting("ignore", "Games that don't count", "Put commas between them. Bongo Cat never counts.", "list", ()),
        Setting("summary", "Say how it went when a game closes", "How long you played, and how many clips, recordings and screenshots you made."),
        Setting("clip_folder", "Clip folder", "Only needed if \"show my last clip\" finds nothing. For example ~/Videos/Medal.", "text", ""),
        Setting("clip_key", "Clip key", "The key that \"clip that\" presses. Use the same one as in Medal.", "text", "F8"),
    ],
    "Experimental": [
        Setting("lists", "Lists", "\"Add milk to my shopping list\", \"what's on my to-do list?\""),
        Setting("math", "Math and units", "\"What's 15 percent of 80?\", \"5 miles in kilometers\". Worked out exactly, without the brain."),
        Setting("picks", "Let him pick", "\"Flip a coin\", \"roll two dice\", \"pick pizza or tacos\", \"what should I play?\""),
        Setting("dictation", "Dictation", "\"Start dictation\", and he types everything you say into the window you are using. Say \"stop\" when you're done, or stay quiet for a minute."),
        Setting("notes", "Voice notes", "\"Take a note\", \"what did I write down today?\" They go in Documents, in Jarvis notes.md."),
        Setting("read_aloud", "Read out loud", "\"Read this to me\" reads the text you selected or copied. Say his name to stop him."),
        Setting("countdown", "Days until", "\"How many days until Christmas?\", \"what day is July 4th?\""),
        Setting("downloads", "Watch my downloads", "\"Tell me when my download is done\", for your Downloads folder and Steam."),
        Setting("find_files", "Find files", "\"Find my file called castle\", \"find the video named boss fight\"."),
        Setting("game_coach", "Game coach", "\"I'm stuck\". He looks at your screen, looks the spot up and gives a small hint without spoilers. Say \"another hint\" for more, or \"I give up\". Needs the brain."),
        Setting("live_vision", "Watch my screen", "\"Watch my screen\", then ask \"what just happened?\" or \"what should I do?\" He keeps the last few minutes in memory only, until \"stop watching\". \"Comment on my game\" makes him talk by himself. Needs the brain."),
        Setting("comments", "How often he comments on your game", "Only after \"comment on my game\".", "choice", "normal", (("calm", "Now and then"), ("normal", "About once a minute"), ("chatty", "All the time"))),
        Setting("blender", "Blender", "\"Rig this character\", \"make him walk\", \"add a cube in Blender\", \"export it for Unity\". While Blender is in front, you can leave out \"in Blender\". It needs one restart of Blender the first time."),
        Setting("filming", "Recording helper", "\"Start recording\" uses OBS if you have it. Say \"that was funny\" while recording, and he writes down the time. \"Title ideas for my video\" needs the brain."),
        Setting("notifications", "Remember notifications", "\"Who just messaged me?\", \"what did I miss?\" He keeps them in memory only, until he closes. Linux only."),
        Setting("announce_messages", "Read new messages out loud", "Everybody in the room hears them, and your call may too. Linux only.", usual=False),
        Setting("game_news", "Game news", "\"What's new in Terraria?\" For your installed Steam games. Steam gets the game's number."),
        Setting("clocks", "World clock and stopwatch", "\"What time is it in Tokyo?\", \"start a stopwatch\". To stop it, just say stop."),
        Setting("quiz", "Quiz me on my notes", "\"Quiz me on my history notes\". He reads the document on this PC, asks five questions and checks your answers. Needs the brain."),
        Setting("youtube_taste", "Get to know me from YouTube", "\"Learn what I like from my YouTube\", or from your YouTube history. He opens the page, reads the titles and tells you what he thinks. He only remembers it if you say yes, and it stays on this PC. Needs the brain."),
        Setting("break_every", "Remind me to take a break from games", "He speaks up in gaming mode too, but not in focus mode.", "choice", "0", (("0", "Never"), ("30", "Every 30 minutes"), ("60", "Every hour"), ("90", "Every hour and a half"), ("120", "Every 2 hours"))),
        Setting("screen_time", "Screen time", "\"What's my screen time today?\", \"how long did I use Discord this week?\" He writes down the names of the apps you use, only on this PC, for 30 days.", usual=False),
    ],
    "Privacy": [
        Setting("history", "Write down what he heard and answered", "It stays on this PC, and helps to find problems."),
    ],
}
ALL = {s.name: s for page in PAGES.values() for s in page}


def pages() -> list[dict]:
    """The pages as the window wants them, with the values of right now."""
    config = load_config()
    homes = {n: section for section, lines in starter_lines().items() for n in lines}
    hidden = {t.setting for name, t in THEMES.items() if name != current()}  # only the one of the theme that is on
    shown = []
    for title, settings in PAGES.items():
        rows = []
        for s in settings:
            if s.name in hidden:
                continue
            value = config.get(homes[s.name], {}).get(s.name, s.usual)
            if s.kind == "list":
                value = ", ".join([value] if isinstance(value, str) else map(str, value))
            elif s.kind == "switch":
                value = value is not False if s.usual else value is True
            elif s.kind in ("text", "long"):
                value = str(value)
            elif s.kind == "choice":
                value = str(value)
                if s.name.endswith("personality") and value.lower() in PRESETS:
                    value = value.lower()
            choices = [list(c) for c in s.choices]
            if s.kind == "choice" and not s.other and value not in [c[0] for c in choices]:
                choices.append([value, "Your own spot" if SPOT.fullmatch(value) else value])  # something the user wrote in the file by hand
            rows.append(asdict(s) | {"value": value, "choices": choices, "usual": None})
        shown.append({"title": title, "rows": rows})
    return shown


def theme() -> str:
    return current()
