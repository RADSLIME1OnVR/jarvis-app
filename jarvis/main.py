import argparse
import atexit
import re
import shutil
import subprocess
import sys
import threading
import time
import wave
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from .apps import CONFIG, App, normalize, edit_config, find_apps, load_aliases, load_config, open_app, read_config, set_setting, still_commented
from .commands import GO_TO, HELLO, OPEN, WAKE, YOURSELF, Reply, find_named, greeting, handle, is_brain_check, is_clip, is_complete, is_goodbye, is_question, is_shut_down, needs_brain, says_his_name, play_request, search_request, start, strip_wake_word, text_to_type, to_analyze
from .folders import handle_folder
from .controls import control
from .discord import is_where_question, where
from .documents import handle_documents
from .games import watch
from .gamefiles import handle_game_files, press
from .hearing import FIXED, names_here, repair, with_his_name, without_fillers, without_the_rest
from .history import note, note_error, recent
from .memory import Memory, handle_memory, is_memory_question
from . import ask, background, blender, briefing, captures, careful, casual, chat, clipboard, clips, clocks, diagnostics, dictation, documents, downloads, endings, experimental, feed, filming, focusing, followup, hands, library, live, notes, notices, party, plugins, routines, screen, screentime, seasons, sessions, sight, state, tasks, timers, tray, workspaces
from .pc import WINDOWS
from .playlists import handle_playlists
from .playtime import handle_playtime
from .modes import GAMING, MODES, NORMAL, Mode, requested_mode
from .mute import lesson, only_one, press_mute, switch_running, take_requests
from .personality import Personality, add_quip, requested_personality
from .process import use_small_cores
from .search import go_to_chat, in_chat, open_ready, open_site, play_last, search, site_address, web_search_site
from .steps import Hands, run_steps, split_steps
from .themes import THEMES, as_called, become, current as current_theme, in_theme, remember_personality, usual_personality
from .typing import CannotType, press_shortcut, type_text


EXAMPLE = "Discord" if WINDOWS else "Vesktop"
panel = screen.Screen(lambda problem: print(problem, flush=True))
sight.out_of_the_way = panel.aside
panel.closed = background.close_all


DONE, ANSWER, ALERT = 0, 1, 2  # how much a message matters: something he did, something to read, something to react to
POPUPS = {"always": DONE, "less": ANSWER, "rarely": ALERT, "never": ALERT + 1}  # the least that still pops up
_readable = True  # whether the last message was on the screen


def pops_up(matters: int) -> bool:
    return matters >= POPUPS.get(str(load_config().get("screen", {}).get("popups", "less")), ANSWER)


def matter_of(asked: str, reply: Reply) -> int:
    """A command that simply worked needs no pop-up. A question, an answer or a problem does."""
    if reply.text.rstrip().endswith("?") or ask.is_waiting():
        return ALERT
    return ANSWER if reply.chat or reply.private or is_question(asked) or TROUBLE.search(reply.text) else DONE


def say(message: str, private: bool = False, matters: int = ANSWER) -> None:
    global _readable
    print("(An answer about a text of yours, which I don't write down.)" if private else message, flush=True)
    chat.add("him", message)
    state.tell(mode="done", reply=message)
    if chat.quiet():  # it was typed in the window, which shows the answer
        return
    shown = pops_up(matters)
    _readable = shown or matters == DONE  # nobody misses a text such as "Opening Discord"
    if not shown:
        return
    if panel.answer(message):
        return
    if WINDOWS:
        from .windows.popup import popup

        popup(message)
    elif shutil.which("notify-send"):
        subprocess.run(["notify-send", "--app-name=Jarvis", "--expire-time=3000", "Jarvis", message], check=False)


_apps: tuple[float, list[App]] = (0.0, [])


def installed() -> list[App]:
    """The apps on this PC, looked up again every few seconds so new ones work without a restart."""
    global _apps
    if not _apps[1] or time.monotonic() - _apps[0] > 10:
        _apps = (time.monotonic(), find_apps())
    return _apps[1]


def respond(text: str, brain, browser: bool = True) -> Reply:
    """Simple commands are instant. Anything else goes to the brain, if it is set up.

    With browser=False, web searches are answered out loud instead of opening the browser.
    """
    if browser:
        return _respond(text, brain, search)
    from .brain import NoBrain

    answered = False

    def search_quietly(place: str, query: str, apps: list[App], aliases: dict[str, list[str]], play: bool) -> str | None:
        nonlocal answered
        site = web_search_site(place, apps, aliases)
        if site is None:
            return search(place, query, apps, aliases, play)
        answered = True
        if site not in ("google", "wikipedia", "reddit"):  # videos and shops are for looking at
            return f"I don't open {place} searches while you're gaming. Say normal mode first if you want it."
        if brain is None:
            return "I need my brain to look things up while you're gaming. To set it up, run jarvis brain."
        try:
            return brain.look_up(query if site == "google" else f"{query} {site}")
        except NoBrain as error:
            print(f"The brain didn't work: {error}", flush=True)
            return "My brain isn't answering, so I couldn't look that up."

    reply = _respond(text, brain, search_quietly)
    return replace(reply, chat=True, important=True) if answered else reply


step_by_step: Callable[[str], Reply] | None = None  # how a running Jarvis does one step of a plan, modes included

SCRAP = re.compile(r"^\W*(?:it|it's|its|the|and|so|but|a|an|i|i'm|um+|uh+|er+m*|hm+|that|that's|this|he|she|they|we|you|to|of|in|is|was|then|like)\W*$", re.IGNORECASE)  # nothing anybody means as a request
TROUBLE = re.compile(r"\b(?:couldn't|can't|cannot|didn't|don't|need|wrong|mistake|failed|problem|missing)\b", re.IGNORECASE)
OPEN_CONFIG = re.compile(
    r"(?:please )?(?:open|show|edit|change)(?: me)?(?: up)? (?:(?:(?:the|my|your|jarvis'?s?|tenna'?s?|ultron'?s?) )?config(?:uration)?(?: file)?|(?:your|jarvis'?s?|tenna'?s?|ultron'?s?) settings(?: file)?)(?: please)?[.!?]*",
    re.IGNORECASE,
)


def can_do_now(command: str, apps: list[App], aliases: dict[str, list[str]]) -> bool:
    """Whether this is a short request that needs no brain and nothing after it."""
    return bool(
        casual.is_about(normalize(command)) or press(normalize(command)) or control(command, apps, aliases)
        or ((found := OPEN.match(normalize(command))) and (find_named(found[1], apps, aliases, exact=True)[0] or site_address(found[1])))
    )  # fmt: skip


def _respond(text: str, brain, searcher: Callable[..., str | None]) -> Reply:
    from .brain import where_am_i

    if reply := party.handle_party(text, brain):  # first, because an answer in a game can look like anything
        return reply
    if reply := experimental.handle_experimental(text, brain):
        return reply
    if reply := seasons.handle(normalize(strip_wake_word(text) or text)):
        return reply
    if reply := timers.handle_timers(text):
        return reply
    if reply := routines.handle_routines(text):
        return reply
    if reply := briefing.handle_briefing(text, user_name()):
        return reply
    waiting = ask.is_waiting() and ask.is_answer(strip_wake_word(text))
    if not waiting and (reply := plugins.handle_plugins(text, lambda step: _respond(step, brain, searcher))):
        return reply
    if reply := tasks.handle_tasks(text, brain, installed, step_by_step or (lambda step: _respond(step, brain, searcher))):
        return reply
    if reply := library.handle_library(text, brain):
        return reply
    if reply := handle_playlists(text):
        return reply
    if is_clip(text):
        return clip()
    if OPEN_CONFIG.fullmatch(strip_wake_word(text).strip()):
        edit_config()
        return Reply("Opening my config file. Save it, and I use the changes from your next command.")
    if reply := sessions.handle_sessions(text) or clips.handle_clips(text) or handle_game_files(text):
        return reply
    if pressing := press(strip_wake_word(text)):
        return pressing()
    if reply := handle_playtime(strip_wake_word(text)):
        return reply
    if is_where_question(strip_wake_word(text)):
        return Reply(where(), chat=True)
    if reply := handle_memory(text, brain.memory if brain else Memory(), getattr(brain, "chat", None)):
        return reply
    if reply := diagnostics.handle_diagnostics(text, brain):
        return reply
    if is_brain_check(text):
        from .brain import check_up

        return Reply(check_up(brain), chat=True)
    apps, aliases = installed(), load_aliases()
    talking = getattr(brain, "asked", 0) and time.monotonic() - getattr(brain, "last_used", 0) < 60 and not WAKE.match(text.strip())
    text = casual.plain(text, apps, aliases, bare=not talking)
    if parts := casual.in_parts(text, apps, aliases, lambda part: can_do_now(part, apps, aliases)):
        done = [_respond(part, brain, searcher) for part in parts]
        return Reply(" ".join(d.text for d in done), any(d.important for d in done))

    def go(name: str) -> str:
        app, _ = find_named(name, apps, aliases)
        return start(app, False, open_app, name) if app else f"I couldn't find an app called {name}."

    def music() -> str:
        app, _ = find_named("spotify", apps, aliases)
        return play_last(app) if app and normalize(app.name) == "spotify" else go("spotify")

    if reply := casual.handle_casual(strip_wake_word(text), music):
        return reply

    def close(name: str) -> bool:
        action = control(f"close {name}", apps, aliases)
        return bool(action and action().text.startswith("Closed"))

    if reply := focusing.handle_focus(text, apps, aliases, close):
        return reply
    looking = searcher is search  # and not answering out loud because of a game

    def launch(app: App, new: bool = False) -> bool:
        followup.went(normalize(app.name))
        return open_app(app, new)

    def ready(app: App, new: bool = False) -> bool:
        followup.went(normalize(app.name))
        return open_ready(app, new)

    if reply := hands.handle_hands(text, apps, aliases, ready):
        return reply
    if reply := clipboard.handle_clipboard(text, brain, apps, aliases, ready, go_to_chat):
        return reply
    if reply := handle_documents(text, brain):
        return reply
    if reply := workspaces.handle_workspaces(text, apps):
        return reply
    if followup.is_result(strip_wake_word(text)):
        return followup.open_nth(strip_wake_word(text))
    if followup.is_full_screen(strip_wake_word(text)):
        return followup.full_screen(strip_wake_word(text), control("full screen this window", apps, aliases))
    if looking:
        text = followup.with_place(text, apps, aliases)
    if question := to_analyze(text):
        if not brain:
            return Reply("I need my brain to look at your screen. Set it up on the Brain page of my app.", chat=True)
        return _ask_brain(brain, question, apps, aliases, lambda *_: None, look=True) or Reply("My brain didn't answer. Ask me how my brain is.", chat=True)
    if action := control(strip_wake_word(text), apps, aliases):
        return action()

    def look_in(place: str, query: str, play: bool) -> str | None:
        done = searcher(place, query, apps, aliases, play)
        if done and (looking or not web_search_site(place, apps, aliases)):
            followup.went(followup.place_of(place, apps, aliases), query)
        return done

    def go_to(name: str, browser: App | None = None) -> str:
        if searcher is not search and not site_address(name):  # open_site would search the web for it
            return look_in("google", name, False) or ""
        followup.went(normalize(name).removesuffix(" website"))
        return open_site(name, browser)

    if steps := split_steps(text):
        return run_steps(steps, apps, aliases, Hands(ready, go_to_chat, in_chat, type_text, look_in, go_to, followup.open_nth))
    if not text_to_type(text) and (done := handle_folder(strip_wake_word(text))):
        return Reply(done)
    reply = handle(text, apps, aliases, launch, type_text, look_in, user_name())
    if not reply.understood and (found := GO_TO.match(strip_wake_word(text))) and site_address(found["name"]):
        return Reply(go_to(found["name"]))
    if brain and (here := where_am_i(strip_wake_word(text), getattr(brain, "city", ""))):
        return Reply(here, chat=True)
    if brain and HELLO.match(strip_wake_word(text)):
        return replace(reply, text=brain.greet_back(strip_wake_word(text), reply.text))
    if reply.understood and brain:
        brain.heard_command(WAKE.sub("", text.strip(), count=1), reply.text)
    if reply.understood or brain is None:
        return reply

    def do_action(phrase: str) -> str:
        if phrase == "resume":
            return casual.play_music(music).text
        action = control(phrase, apps, aliases)
        return action().text if action else ""

    brain.do_action = do_action
    return _ask_brain(brain, WAKE.sub("", text.strip(), count=1), apps, aliases, look_in, launch=launch) or reply


def _ask_brain(brain, question: str, apps: list[App], aliases: dict, look_in: Callable, look: bool = False, launch: Callable = open_app) -> Reply | None:
    """The brain's answer, or None if it doesn't work."""
    from .brain import NoBrain

    print("Thinking...", flush=True)
    try:
        return brain.ask(question, apps, aliases, launch, type_text, look_in, **({"look": True} if look else {}))
    except NoBrain as error:
        print(f"The brain didn't work: {error}", flush=True)
        return None


def clip() -> Reply:
    key = str(load_config().get("games", {}).get("clip_key", "F8"))
    try:
        press_shortcut(key)
    except CannotType as error:
        return Reply(str(error))
    return Reply(f"Clipped with {key}.", important=False)  # Medal plays its own sound


def user_name() -> str:
    return str(load_config().get("voice", {}).get("name", ""))


def wanted_personality(text: str) -> Personality | None:
    """The one the user asks for by voice, as the theme would do it."""
    wanted = requested_personality(text, usual_personality())
    return wanted and in_theme(wanted, current_theme())


def load_brain():
    from .brain import Brain, saved_model

    model = saved_model()
    if not model:
        return None
    brain = Brain(model, load_config().get("brain", {}) | {"user": user_name()})
    brain.personality = usual_personality()
    return brain


LOUD = 600  # any voice reaches this, of 32768. A microphone that is off, or the wrong one, doesn't.


def with_a_beat(frames):
    """Every bit of sound that is listened to shows that he isn't stuck."""
    for frame in frames:
        background.beat()
        yield frame


def telling_when_loud(frames):
    """The same frames. The window's test wants to know whether the microphone hears anything."""
    import numpy as np

    told = 0.0
    for frame in frames:
        if time.monotonic() - told > 5 and np.abs(frame.astype(np.int32)).max() > LOUD:
            told = time.monotonic()
            state.tell(sound=time.time())
        yield frame


def test_sound() -> None:
    """Say something, for the window to ask whether the user heard it."""
    from .voice import Speaker

    settings, look = voice_settings(), load_config().get("screen", {})
    mode = "sometimes" if settings["speak"] == "never" else settings["speak"]
    speak = Speaker(mode, settings["volume"], settings["robotic"], settings["voice"], lambda: screen.theme_on(look) == "tenna" and look.get("blips") is not False)
    if speak.voice.problem:
        sys.exit(speak.voice.problem)
    speak("If you can hear this, everything works.", True)
    speak.wait()


def wav_frames(path: Path):
    import numpy as np

    from .listen import FRAME, RATE

    with wave.open(str(path)) as wav:
        if (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) != (RATE, 1, 2):
            sys.exit("The recording must be 16 kHz, mono, 16-bit WAV.")
        audio = np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16)
    for start in range(0, len(audio) - FRAME + 1, FRAME):
        yield audio[start : start + FRAME]


def config_saved() -> int:
    """When the config was last saved."""
    try:
        return CONFIG.stat().st_mtime_ns
    except OSError:
        return 0


def config_hints() -> str:
    """What in the config does nothing, and why."""
    unknown = read_config()[1]
    commented = still_commented(CONFIG.read_text()) if CONFIG.exists() else []
    hints = f"I don't know these settings: {', '.join(unknown)}\n" if unknown else ""
    return hints + "".join(f"Your new {name} does nothing yet. Remove the # in front of it.\n" for name in commented)


def voice_settings() -> dict:
    """The [voice] settings, checked and with the usual values filled in."""
    from .voice import DEFAULT, DEFAULT_VOLUME, KINDS

    settings = {"speak": "sometimes", "volume": DEFAULT_VOLUME, "robotic": None, "voice": DEFAULT, "words": []}
    settings |= load_config().get("voice", {})
    if settings["speak"] not in ("always", "sometimes", "never"):
        raise RuntimeError('In config.toml, speak must be "always", "sometimes" or "never".')
    for name in ("volume", "robotic"):
        if name == "robotic" and settings[name] is None:
            continue  # every voice has its own usual amount
        if not isinstance(settings[name], (int, float)) or not 0 <= settings[name] <= 1:
            raise RuntimeError(f"In config.toml, {name} must be a number from 0 to 1.")
    settings["voice"] = str(settings["voice"]).lower()
    if settings["voice"] not in KINDS:
        raise RuntimeError(f"In config.toml, voice must be one of: {', '.join(KINDS)}.")
    words = settings["words"]
    settings["words"] = [words] if isinstance(words, str) else [str(w) for w in words]
    return settings


def alone(mode: str, patience: float = 20) -> bool:
    """Whether this is the only Jarvis. If not, the other one gets the mode, as soon as it has loaded."""
    until = time.monotonic() + patience
    while True:
        if switch_running(mode):
            print(f"Jarvis is already running, so I switched it to {mode} mode.")
            return False
        if only_one():
            return True
        if time.monotonic() > until:
            print("Another Jarvis is still starting up, so I left it to that one.")
            return False
        time.sleep(0.2)


def listen(recording: Path | None, mode_name: str = "") -> None:
    from .listen import WAITS, Ears, Microphone, Transcriber
    from .voice import ASK, Speaker, list_voices, requested_voice

    if recording is None and not WINDOWS and not shutil.which("parec"):
        sys.exit("I can't reach the microphone because parec is missing. Run: sudo pacman -S libpulse")
    start_mode = mode_name or load_config().get("voice", {}).get("mode", "normal")
    if start_mode not in MODES:
        raise RuntimeError('In config.toml, mode must be "normal" or "gaming".')
    if recording is None and not alone(start_mode):
        return
    print("Starting up. The first run downloads the speech models, so it takes longer.", flush=True)
    settings = voice_settings()
    personality = configured = usual_personality()
    use_small_cores()
    ears = Ears()
    sound = tuple(settings[k] for k in ("speak", "volume", "robotic", "voice"))

    def readable() -> bool:
        """Whether answers show on the Tenna screen with its talking sounds."""
        return _readable and panel.on() and panel.theme == "tenna" and load_config().get("screen", {}).get("blips") is not False

    speak = Speaker(*sound, readable)
    transcriber = Transcriber(settings["words"])
    threading.Thread(target=lambda: transcriber.expect(names_here(installed())), daemon=True).start()  # Windows takes a while to list its apps
    ears.check, ears.aside, ears.ways = transcriber.without_hints, transcriber.aside, transcriber.ways
    print(f'Ready. Say "Hey Jarvis, open {EXAMPLE}". Press Ctrl+C to stop.', flush=True)
    print(f"Personality: {personality.name}. Settings: {CONFIG}", flush=True)
    saved = config_saved()
    print(config_hints(), end="", flush=True)
    brain = load_brain()
    if brain:
        brain.told = say
    microphone = None if recording else Microphone(patient=background.MINE)
    frames = with_a_beat(telling_when_loud(microphone)) if microphone else wav_frames(recording)

    if microphone and WINDOWS:
        from .listen import RATE
        from .windows.pc_sound import PcSound

        pc_sound = PcSound()
        ears.pc_sound = lambda seconds: pc_sound.last(seconds, RATE)
    ears.saying = lambda: speak.saying()  # speak changes when the settings do

    def show_panel() -> str:
        """Turn the animated screen on or off, as the settings and the mode say. Returns a problem, if there is one."""
        wanted = load_config().get("screen", {})
        ears.theme = screen.theme_on(wanted)
        ears.waits = WAITS["patient"] if careful.is_on() else WAITS.get(load_config().get("voice", {}).get("wait"), WAITS["normal"])
        ears.strict = load_config().get("voice", {}).get("strict_name") is not False
        ears.name_last = load_config().get("voice", {}).get("name_last") is not False
        if wanted.get("animated") is True and (current.talkative or wanted.get("animated_in_games") is True):
            problem = panel.start(str(wanted.get("place", "bottom")), screen.theme_in(wanted), wanted.get("size", 1.0))
            show_eye()
            return problem
        panel.stop()
        return ""

    def show_eye() -> None:
        """The sign that he is watching. Not over a game, where a window on top costs speed."""
        panel.watching(live.on() and current is not GAMING)

    def change_voice() -> None:
        nonlocal settings, sound, speak
        settings = voice_settings()
        if (new_sound := tuple(settings[k] for k in ("speak", "volume", "robotic", "voice"))) != sound:
            speak.wait()
            sound, speak = new_sound, Speaker(*new_sound, readable)
            if speak.voice and speak.voice.problem:
                say(speak.voice.problem)

    def change_character() -> None:
        """Follow the theme, after the screen or its theme was changed by voice."""
        nonlocal personality, configured
        if (chosen := usual_personality()) != configured:
            personality = configured = chosen
            if brain:
                brain.personality = chosen

    def refresh() -> None:
        """Use the config again if the user saved it since last time."""
        nonlocal personality, configured, brain, saved
        if (now := config_saved()) == saved:
            return
        saved = now
        try:
            read_config()
            voice_settings()
        except RuntimeError as error:
            say(f"I kept the old settings. {error}")
            if current.talkative:
                speak("There is a mistake in the config, so I kept the old settings.", True)
            return
        change_voice()
        transcriber.words = settings["words"]
        if (chosen := usual_personality()) != configured:
            personality = configured = chosen
        old_brain, brain = brain, load_brain()
        if brain:
            if old_brain:
                brain.continue_from(old_brain)
            brain.told = say
            brain.personality = personality
            if old_brain and old_brain.personality.who != personality.who:
                brain.history.clear()  # the theme changed, and he would copy how the other one talked
            live.brain = brain
            brain.watching = live.on()
            brain.follow(current)
        show_panel()
        if microphone:
            notices.start()
        say(f"I loaded your new settings. Personality: {personality.name}.", matters=DONE)
        print(config_hints(), end="", flush=True)

    def sit_out() -> None:
        """Hear nothing while the user reads sentences to teach him his voice, or he'd do what they say. This isn't muting, so he says nothing."""
        microphone.toggle_mute()
        state.tell(lesson=True)
        while lesson():
            time.sleep(0.2)
        microphone.toggle_mute()
        state.tell(lesson=False)

    def toggle_mute() -> None:
        if state.now().get("lesson"):
            return
        if lesson() and not microphone.muted:
            state.tell(lesson=True)
            threading.Thread(target=sit_out, daemon=True).start()
            return
        microphone.toggle_mute()
        state.tell(muted=microphone.muted)
        say("You are muted. Press the key again when you want me." if microphone.muted else "I'm listening again.", matters=ALERT)

    def set_mode(mode: Mode) -> None:
        nonlocal current, automatic
        current, automatic = mode, False
        state.tell(gaming=mode is GAMING)
        ears.wake_threshold = mode.wake_threshold
        ears.every_sentence = mode is not GAMING
        if brain:
            brain.follow(mode)
            if mode is GAMING:
                brain.unload()
        if ready and (problem := show_panel()):
            say(problem)

    current, automatic = NORMAL, False  # automatic: a game turned gaming mode on, not the user
    ready = False  # the first mode comes before there is anything to show
    set_mode(MODES[start_mode])
    ready = True
    atexit.register(panel.stop)
    if problem := show_panel():
        say(problem)
    if current.talkative:
        hello = " ".join(filter(None, (greeting(user_name()), seasons.greeting(), personality.greeting)))
        if speak.blips_only():
            say(hello)
        speak(hello, True)

    def switch(name: str) -> None:
        if name in MODES:
            set_mode(MODES[name])
            say(MODES[name].hello)
        elif name == "look":  # the user changes his spot or size in the window right now
            threading.Thread(target=show_spot, daemon=True).start()

    def show_spot() -> None:
        if problem := show_panel():
            say(problem, matters=ALERT)
        else:
            panel.answer("This is my spot now.")

    def do_step(text: str) -> Reply:
        """One step of a routine."""
        nonlocal personality
        if mode := requested_mode(text):
            set_mode(mode)
            return Reply(mode.hello)
        if wanted := wanted_personality(text):
            personality = wanted
            if brain:
                brain.personality = wanted
            return Reply(wanted.hello)
        return respond(text, brain, current.searches_open_browser)

    def do_all(steps: list[str]) -> Reply:
        with busy:
            return routines.run(steps, do_step)

    global step_by_step
    step_by_step = do_step
    attention = 0.0  # when the user last talked to him, so he doesn't talk in between by himself
    busy = threading.Lock()  # a game can start while the user is asking for something
    playing = ""

    def game_changed(game: str | None) -> None:
        nonlocal automatic, playing
        steps = routines.for_game(game or playing, started=bool(game))
        playing = game or ""
        _switch_for_game(game)
        if steps:
            say(do_all(steps).text)

    def game_closed(game: str, seconds: float) -> None:
        if summary := sessions.closed(game, seconds):
            say(summary)

    def time_is_up(kind: str, words: str) -> None:
        """Rings in gaming mode too. A timer rings for about five seconds, an alarm for half a minute."""
        try:
            timers.bell.ring(settings["volume"], {"timer": 3, "reminder": 1}.get(kind, 20))
        except OSError as error:  # without a sound the words still come
            note_error("ringing", error)
        say(words, matters=ALERT)
        end = time.monotonic() + (32 if kind == "alarm" else 6)
        while timers.bell.ringing() and time.monotonic() < end:
            time.sleep(0.1)
        if not timers.bell.stopped:  # after his name, the user wants to say something
            speak(words, True)

    def speak_up(words: str) -> None:
        say(words, matters=ALERT)
        speak(words, True)

    blender.tell = downloads.tell = feed.tell = notices.tell = live.tell = speak_up
    live.quiet = lambda: not speak.talking() and not busy.locked() and time.monotonic() - attention > 10
    live.sign = show_eye
    live.running = True

    def _switch_for_game(game: str | None) -> None:
        nonlocal automatic
        if game and current is NORMAL:
            set_mode(GAMING)
            automatic = True
            say(f"{game} is running, so I'm in gaming mode.", matters=DONE)
        elif not game and automatic:
            set_mode(NORMAL)
            say("Game over. I'm back in normal mode.", matters=DONE)

    if microphone:
        take_requests(toggle_mute, switch)
        state.begin()
        chat.begin()
        atexit.register(chat.end)

        def typed_something(words: str) -> None:
            ears.typed.append(words)
            microphone.nudge()

        chat.watch(typed_something)
        background.watch_myself(lambda: microphone.muted)
        tray.show(toggle_mute)
        state.tell(ready=True, gaming=current is GAMING)
        watch(game_changed, game_closed)
        timers.watch(time_is_up)
        notices.start()
        screentime.watch(speak_up, installed)
        if focusing.is_on():  # from before a restart
            focusing.hold_notifications()
        atexit.register(lambda: captures.stop() if captures.recording_here else None)

    def just_a_word(text: str, ago: float) -> str:
        """What counts without his name: "stop" for a stopwatch or an alarm, "that was funny" while recording, and "no, I said ..."."""
        command = normalize(text)
        if timers.bell.ringing() and clocks.BARE_STOP.match(command):
            timers.bell.stop()
            return ""
        return clocks.just_stop(text, ago) or filming.just_mark(command) or careful.just_no(text)

    ears.unnamed = just_a_word
    ears.expects_word = lambda: clocks.running() or timers.bell.ringing() or filming.running() or careful.may_correct()

    def simple(text: str) -> bool:
        """Whether this is one of the commands with their own words."""
        command = strip_wake_word(text)
        return bool(
            is_where_question(command) or is_brain_check(text) or is_memory_question(text) or is_clip(text) or is_goodbye(text) or is_shut_down(text)
            or clipboard.is_short(command) or workspaces.is_about(command) or timers.is_complete(command) or plugins.is_about(command) or tasks.is_about(command) or library.is_about(command) or clips.is_about(command) or press(command) or hands.is_about(command) or feed.is_about(command) or diagnostics.is_about(command) or followup.is_result(command) or followup.is_full_screen(command)
            or requested_mode(text) or screen.requested(text) is not None or screen.requested_theme(text) or requested_voice(command) or wanted_personality(text)
        )  # fmt: skip

    def makes_sense(text: str) -> bool:
        apps, aliases = installed(), load_aliases()
        command = strip_wake_word(text)
        return bool(
            experimental.is_about(command) or casual.plain(text, apps, aliases) != text or casual.is_about(command) or timers.is_about(command) or routines.find_routine(text) or routines.is_making(text) or control(command, apps, aliases) or split_steps(text) or simple(text) or clipboard.is_about(command) or documents.is_about(command)
            or play_request(command, apps, aliases) or search_request(command) or OPEN.search(command) or HELLO.match(command)
        )  # fmt: skip

    def hear_again(text: str) -> str:
        """The text with learned corrections. Unless it's a command beyond doubt, he listens more closely."""
        text = careful.fix(text)
        if current.talkative and not clear(text):
            surer = careful.fix(ears.as_jarvis(transcriber.surer(), ears.woken))
            if bool(WAKE.match(surer)) == bool(WAKE.match(text)) and re.search(r"\w", strip_wake_word(surer)):
                text = surer
        short = len(text.split()) <= 9 and not is_question(text)
        if (careful.is_on() or short) and WAKE.match(text) and not makes_sense(text) and not notes.is_waiting():
            other = careful.fix(ears.as_jarvis(transcriber.again()))
            if WAKE.match(other) and makes_sense(other):
                return other
        return text

    def clear(text: str) -> bool:
        """Whether this is a whole command beyond doubt."""
        apps, aliases, command = installed(), load_aliases(), strip_wake_word(text)
        return bool(command) and bool(YOURSELF.match(command) or command in FIXED or control(command, apps, aliases) or OPEN.match(command) and is_complete(text, apps, aliases, exact=True))

    def nothing_said(text: str) -> bool:
        """Whether this is only a scrap like "It's", without his name and without a question that it could answer."""
        return not WAKE.match(text) and not ask.is_waiting() and not notes.is_waiting() and not party.is_on() and bool(SCRAP.match(text))

    def did_you_mean(text: str, no_app: bool = False) -> Reply | None:
        """A question back: about an app with almost this name, or in the sick voice mode about a command that is almost the same."""
        if not WAKE.match(text) or notes.is_waiting() or party.is_on():
            return None
        guess = careful.guess(text, (lambda text: False) if no_app else makes_sense, [a.name for a in installed()] if no_app else [])
        if not guess:
            return None
        wrong = strip_wake_word(text)

        def do() -> Reply:
            careful.learn(wrong, guess)
            return do_step(f"Jarvis, {guess}")

        return ask.first(f"Did you mean: {guess}?", do, "OK. Say it once more, please.", 20)

    def answer(text: str, typed: bool) -> Reply:
        if not typed and (question := did_you_mean(text)):
            return question
        reply = respond(text, brain, current.searches_open_browser)
        if typed or not reply.text.startswith("I couldn't find an app called"):
            return reply
        return did_you_mean(text, no_app=True) or reply

    def is_done(text: str) -> bool:
        apps, aliases = installed(), load_aliases()
        if routines.is_making(text):
            return False
        if ears.woken and YOURSELF.match(strip_wake_word(with_his_name(text, clear))):
            return True
        if routines.find_routine(text):
            return True
        if normalize(strip_wake_word(text)) in FIXED:
            return True
        steps = split_steps(text)
        if control(strip_wake_word(text), apps, aliases):
            return True
        if (plain := casual.plain(text, apps, aliases)) != text and " " in strip_wake_word(text) and control(plain, apps, aliases):
            return True
        if casual.is_finished(strip_wake_word(text)):
            return True
        if steps and steps[-1].enter and not steps[-1].guessed:  # "... and send it" is clearly the end
            return True
        if steps:
            return False
        if simple(text) or is_complete(text, apps, aliases) or repair(text, makes_sense) != text:
            return True
        if brain and needs_brain(text) and current is NORMAL:  # while gaming, only load it for a real question
            brain.wake_up(apps, aliases)  # get ready while waiting to hear if there is more
        return False

    def blip_if_quiet(words: str) -> None:
        """Talking sounds for an answer that is shown on the Tenna screen but not said out loud."""
        if readable() and not speak.talking():
            speak.blip(words)

    def on_wake() -> None:
        nonlocal attention
        attention = time.monotonic()
        speak.hush()  # saying his name interrupts him
        timers.bell.stop()
        print("Listening...", flush=True)
        state.tell(mode="listening", heard="")
        if pops_up(DONE):
            panel.listening()

    for text in ears.commands(frames, on_wake, transcriber.text, is_done):
        typed = ears.was_typed
        if microphone and microphone.muted and not typed:
            continue
        chat.quiet_for = threading.get_ident() if typed else None
        if typed:
            speak.hush()
        if recording:
            speak.wait()  # a recording doesn't pause while he talks
        if dictation.is_on() and not typed:
            wrote = dictation.hear(text)
            say("Typing..." if wrote.private else wrote.text)  # the words are in the window already
            if wrote.important:
                speak(wrote.text, True)
            # What was said while he typed is kept, because the user just goes on talking.
            ears.keep_listening, ears.patience = dictation.is_on(), dictation.QUIET if dictation.is_on() else 0.0
            continue
        if not typed:
            if nothing_said(text):
                ears.keep_listening = True  # the user is still thinking, or somebody else talked
                continue
            if ears.woken:
                text = with_his_name(text, clear)
            text = hear_again(without_the_rest(without_fillers(text), clear, makes_sense))
            if (fixed := careful.correction(text, makes_sense)) and not party.is_on():
                if notes.is_about(normalize(fixed[1])):  # the wrong one is in there already
                    notes.handle("delete my last note", "")
                text = f"Jarvis, {fixed[0]}"
            text = repair(text, makes_sense)
            careful.heard(text)
        said = as_called(text, ears.called)
        print(f"Heard: {said}", flush=True)
        refresh()
        chat.add("you", said)
        state.tell(mode="thinking", heard=said, reply="")
        if not typed:
            if pops_up(DONE):
                panel.heard(said)
        said_to_him = strip_wake_word(text) or normalize(text)
        if not ask.is_answer(said_to_him) and not tasks.SHOW.match(said_to_him):
            ask.forget()  # a "yes" to something else must never shut down the PC
        if is_goodbye(text) and not ask.is_waiting() and not party.is_on():  # a "no" is an answer then
            print("OK.", flush=True)
            continue
        if theme := screen.requested_theme(text):
            become(theme)
            saved = config_saved()
            change_character()
            personality = configured  # also after "be funny"
            if brain:
                brain.personality = personality
                brain.history.clear()  # or he would copy how the other one talked
            panel.stop()
            problem = show_panel()
            change_voice()
            hello = THEMES[theme].hello
            say(problem or hello + ("" if panel.on() else " You'll see my new look when you leave gaming mode."), matters=ALERT)
            if current.talkative and not problem:
                speak(hello, True)
            if microphone:
                microphone.forget()
            continue
        wanted_voice = requested_voice(strip_wake_word(text))
        if wanted_voice is not None or ASK.match(strip_wake_word(text)):
            if wanted_voice:
                print("Getting that voice ready. The first time, it has to be downloaded.", flush=True)
                set_setting("voice", wanted_voice)
                refresh()
                failed = speak.voice and speak.voice.problem
                hello = "I couldn't download that voice. Is the internet working?" if failed else f"This is my {wanted_voice} voice. How do I sound?"
                if wanted_voice == "blips" and not readable():
                    hello = "I'll use my talking sounds while my Tenna screen is on. Without it, I use words."
            else:
                hello = ("I don't have that voice. " if wanted_voice == "" else "") + list_voices()
            say(hello)
            speak(hello, True)
            if microphone:
                microphone.forget()
            continue
        if change := screen.arranged(text, load_config().get("screen", {}).get("size", 1.0)):
            set_setting(*change)
            set_setting("animated", "true")
            saved = config_saved()
            say(show_panel() or ("Like this?" if panel.on() else "Done. You'll see it when you leave gaming mode."), matters=ALERT)
            continue
        if (wanted_panel := screen.requested(text)) is not None:
            set_setting("animated", "true" if wanted_panel else "false")
            saved = config_saved()
            change_character()
            problem = show_panel()
            hello = problem or ("Here is my screen." if panel.on() else "My screen will come up when you leave gaming mode." if wanted_panel else "I turned my screen off.")
            say(hello, matters=ALERT)
            if current.talkative or problem:
                speak(hello, bool(problem))
            if microphone:
                microphone.forget()
            continue
        routine = routines.find_routine(text)
        if not routine and (mode := requested_mode(text)):
            set_mode(mode)
            hello = f"{mode.hello} {endings.after(text, mode.hello, settings)}".strip()
            say(hello)
            if mode.talkative:
                speak(hello, True)
            if microphone:
                microphone.forget()
            continue
        if not routine and (wanted := wanted_personality(text)):
            remember_personality(wanted)
            saved, configured = config_saved(), usual_personality()
            personality = wanted
            if brain:
                brain.personality = wanted
            hello = f"{wanted.hello} {endings.after(text, wanted.hello, settings)}".strip()
            say(hello)
            if current.talkative:
                speak(hello, True)
            if microphone:
                microphone.forget()
            continue
        if is_shut_down(text) and not typed and not says_his_name(text):  # maybe somebody in a video, while he waits for a reply
            say("If you want me to turn off, say my name with it.")
            continue
        if is_shut_down(text):
            farewell = f"{personality.farewell}, {user_name()}." if user_name() else f"{personality.farewell}."
            farewell = f"{farewell} {endings.after(text, farewell, settings)}".strip()
            say(farewell)
            if current.talkative:
                speak(farewell, True)
                speak.wait()
            return
        transcriber.expect([*names_here(installed()), *careful.words()])  # a new app or playlist
        started = time.monotonic()
        early: list[str] = []  # what he said while the brain was still writing

        def part(words: str) -> None:
            early.append(words)
            state.tell(mode="writing", reply=" ".join(early))
            if not typed:
                if pops_up(ANSWER):
                    panel.part(" ".join(early))
                speak.more(words)

        if brain:
            brain.speak_part = None if routine else part
        try:
            if routine:
                print(f"Routine: {', '.join(routine[1])}", flush=True)
                reply = do_all(routine[1])
            else:
                with busy:
                    reply = answer(text, typed)
        except Exception as error:  # one command that goes wrong mustn't stop Jarvis
            note_error(f"doing {text!r}", error)
            reply = Reply("Something went wrong with that. To see what, run jarvis history.")
        reply = replace(reply, text=add_quip(reply.text, personality))
        ending = "" if reply.aloud or dictation.is_on() else endings.after(text, reply.text, settings)
        if settings.get("history") is not False:
            note(text, "(about a text of yours)" if reply.private else reply.text)
        clipboard.last_answer = reply.text
        say(f"{reply.text} {ending}".strip(), reply.private, matter_of(text, reply))
        print(f"({time.monotonic() - started:.1f} seconds to answer)", flush=True)
        if brain and (slow := brain.why_slow()):
            print(slow, flush=True)
        whole, begun = " ".join(f"{reply.text} {ending}".split()), " ".join(" ".join(early).split())
        if begun and begun in whole:
            speak.more(whole.replace(begun, "", 1).strip())
        elif reply.aloud:
            speak.aloud(reply.text)
        elif current.talkative or reply.chat or is_question(text):
            if begun:  # the answer became another one
                speak.hush()
            if ending and not reply.important and settings["speak"] == "sometimes" and not speak.blips_only():
                speak(ending, True)  # nobody needs to hear what was typed, but the ending always comes
            else:
                speak(f"{reply.text} {ending}".strip(), reply.important)
        if not reply.aloud and not begun:
            blip_if_quiet(f"{reply.text} {ending}".strip())
        attention = time.monotonic()
        transcriber.expect_answer(ask.is_waiting())
        ears.asked = reply.text.rstrip().endswith("?")
        ears.keep_listening = reply.chat and current.conversation and settings.get("conversation") is not False
        if dictation.is_on():
            ears.keep_listening, ears.patience = True, dictation.QUIET
        if typed:
            ears.asked, ears.keep_listening = False, dictation.is_on()
            continue
        if microphone:
            microphone.forget()


def gaming() -> None:
    """The gamingjarvis command: Jarvis with the lowest use of the PC."""
    main("gaming")


def main(mode: str = "") -> None:
    parser = argparse.ArgumentParser(prog="jarvis", description=f'Say "Hey Jarvis, open {EXAMPLE}".')
    parser.add_argument("--wav", type=Path, help="listen to a recording instead of the microphone")
    commands = parser.add_subparsers(dest="command")
    typed = commands.add_parser("do", help='type a command, for example: jarvis do "open vesktop"')
    typed.add_argument("text", nargs="+")
    commands.add_parser("apps", help="list the apps Jarvis can open")
    commands.add_parser("mute", help="mute or unmute the running Jarvis; made for a keyboard shortcut")
    commands.add_parser("config", help="change the settings")
    checking = commands.add_parser("check", help="test every part of Jarvis: hearing, voice, brain, permissions and more")
    checking.add_argument("--lines", action="store_true", help=argparse.SUPPRESS)  # for the window
    commands.add_parser("usage", help="show what Jarvis and other programs use right now")
    context = commands.add_parser("context", help="show what Jarvis knows about you, or remove something: jarvis context forget 2")
    context.add_argument("forget", nargs="?", choices=["forget"])
    context.add_argument("number", nargs="?", type=int)
    pictures = commands.add_parser("sprites", help="use your own pictures for the Tenna theme, from a zip file or folder; off removes them")
    pictures.add_argument("source")
    noise = commands.add_parser("blips", help="use your own recording for the talking sounds; off goes back to the built-in ones")
    noise.add_argument("source")
    setting = commands.add_parser("set", help="change one setting, for example: jarvis set name Tony")
    setting.add_argument("name")
    setting.add_argument("value", nargs="+")
    thinking = commands.add_parser("brain", help="set up the Ollama brain, or turn it off")
    thinking.add_argument("switch", nargs="?", choices=["off"])
    commands.add_parser("update", help="get the newest version, or go back with: jarvis update --undo")  # see start.py
    past = commands.add_parser("history", help="show what Jarvis heard, answered and got wrong")
    past.add_argument("count", nargs="?", type=int, default=20)
    args = parser.parse_args()

    try:
        if args.command == "do":
            text = " ".join(args.text)
            brain = load_brain()

            def do_step(step: str) -> Reply:
                if mode := requested_mode(step):
                    return Reply(mode.hello if switch_running(mode.name) else "")
                return respond(step, brain)

            routine = routines.find_routine(text)
            answer = (routines.run(routine[1], do_step) if routine else respond(text, brain)).text
            if ask.is_waiting() and sys.stdin.isatty():
                print(answer, flush=True)
                while tasks.SHOW.match(said := normalize(input("> "))):
                    print(respond(said, brain).text, flush=True)
                answer = ask.answer(said or "no")
                answer = answer().text if answer else "OK, I won't."
            elif re.search(r"shut down|restart", answer):
                answer = answer.replace("Say yes or no.", f"If so, type: yes, {'shut down' if 'shut down' in answer else 'restart'} the PC.")
            else:
                answer = answer.replace("Say yes or no.", "I only do this after a yes, so ask me out loud, or in a terminal.")
            say(f"{answer} {endings.after(text, answer, load_config().get('voice', {}))}".strip())
        elif args.command == "apps":
            print("\n".join(sorted((a.name for a in find_apps()), key=str.lower)))
        elif args.command == "mute":
            print(press_mute())
        elif args.command == "config":
            print(edit_config())
        elif args.command == "check":
            if not args.lines:
                print("Checking every part, this can take half a minute...", flush=True)
            checks = diagnostics.look(load_brain(), load_config().get("voice", {}))
            print(diagnostics.lines(checks) if args.lines else diagnostics.written(checks))
        elif args.command == "usage":
            from .usage import report

            print(report())
        elif args.command == "context":
            from .context import forget, report as known

            print(forget(Memory(), args.number) if args.forget and args.number else known(Memory()))
        elif args.command == "blips":
            from . import blips

            print(blips.remove() if args.source == "off" else blips.install(Path(args.source)))
        elif args.command == "sprites":
            from .screen import poses

            print(poses.remove() if args.source == "off" else poses.install(Path(args.source)))
            if CONFIG.exists():
                CONFIG.touch()  # so a running Jarvis looks again with the next command
        elif args.command == "set":
            print(set_setting(args.name, " ".join(args.value)))
        elif args.command == "brain":
            from .brain_setup import set_up, turn_off

            print(turn_off() if args.switch == "off" else set_up())
        elif args.command == "history":
            print(recent(max(1, args.count)))
        else:
            listen(args.wav, mode)
    except KeyboardInterrupt:
        print("\nGoodbye.")
    except (RuntimeError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(f"Jarvis had to stop: {error}")


if __name__ == "__main__":
    main()
