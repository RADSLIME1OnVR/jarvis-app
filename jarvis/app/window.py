"""The window itself. It only shows things and passes on clicks; the listening Jarvis is a program of its own."""

import os
import subprocess
import sys
import threading
import time
from datetime import date
from pathlib import Path

os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")  # the window brings its own looks
if sys.platform != "win32":
    os.environ.setdefault("QT_QPA_PLATFORMTHEME", "xdgdesktopportal")  # KDE's own file picker

from PySide6.QtCore import Property, QObject, QProcess, QProcessEnvironment, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QGuiApplication, QIcon
from PySide6.QtQml import QQmlApplicationEngine

from .. import backup, background, blips, chat, history, mute, odd, own_voice, plugins, routines, seasons, state
from ..apps import CONFIG, edit_config, load_config, set_setting
from ..brain import SAVED, saved_model
from ..memory import ChatMemory, Memory
from ..personality import CLASSIC
from ..pc import DATA_HOME, WINDOWS
from ..process import open_detached, open_path
from ..screen import poses
from ..themes import THEMES, become, usual_personality
from ..update import undo_possible, version
from . import places, settings

HERE = Path(__file__).parent
ASKED = DATA_HOME / "jarvis" / "asked"  # there once the user was asked how he should act
TABLES = ("game_commands", "aliases", "playlists", "routines", "when_playing")
TERMINALS = (["kitty"], ["konsole", "-e"], ["alacritty", "-e"], ["foot"], ["xterm", "-e"])


class Bridge(QObject):
    news = Signal()  # what Jarvis is doing changed
    learned = Signal()  # his memory changed
    changed = Signal()  # a setting changed
    said = Signal(str, arguments=["text"])  # something to tell the user at the bottom of the window
    answered = Signal(str, str, arguments=["command", "answer"])  # for a typed command
    setupNews = Signal()
    testNews = Signal()
    readingNews = Signal()
    updated = Signal(bool, str, arguments=["worked", "text"])

    def __init__(self) -> None:
        super().__init__()
        self._news: dict = {}
        self._known: tuple = ()
        self._memory, self._chat = Memory(), ChatMemory()
        self._starting = False
        self._keeper: subprocess.Popen | None = None  # what looks after him, where systemd doesn't
        self._asked, self._coming = 0.0, False
        self._jobs: set[QProcess] = set()
        self._brain_check = ""
        self._checks: list[dict] = []
        self._looking_around = False
        self._smarter = False
        threading.Thread(target=self._look_at_card, daemon=True).start()  # the driver can take a second to answer
        self._checking = self._check_again = False
        self._setup = {"running": False, "part": 0.0, "text": "", "problem": "", "pc": ""}
        self._start_again = self._test_next = False
        self._test, self._test_began, self._spoke = "", 0.0, False
        self._reading: dict = {"step": ""}
        self._reader: QProcess | None = None
        self._opened = time.time()
        self._timer = QTimer(self, interval=250)
        self._timer.timeout.connect(self._look)
        self._timer.start()
        self._look()

    # ---- what he is doing

    def _look(self) -> None:
        if (known := (self.facts, self.chatNotes)) != self._known:  # he learns while the window is open
            self._known = known
            self.learned.emit()
        if background.closed_since(self._opened):  # with the X on his chat bar
            QGuiApplication.quit()
            return
        now = state.read() or {}
        now["running"] = bool(now)
        if self._starting:
            if now.get("ready"):
                self._starting = False
            elif not self._is_coming():
                self._starting = False
                self.said.emit(self._last_words())
        elif not now["running"] and self._is_coming():  # with the PC, or again after a crash
            self._starting = True
        if self._start_again and not now["running"] and not self._starting:
            self._start_again = False
            QTimer.singleShot(0, self.start)
        now["starting"] = self._starting
        self._go_on_testing(now)
        if now != self._news:
            self._news = now
            self.news.emit()

    def _is_coming(self) -> bool:
        if self._keeper:
            return self._keeper.poll() is None
        if time.monotonic() - self._asked > 2:  # asking starts a program
            self._asked, self._coming = time.monotonic(), background.coming()
        return self._coming

    @staticmethod
    def _last_words() -> str:
        try:
            lines = [line for line in background.OUTPUT.read_text(errors="replace").splitlines() if line.strip()]
        except OSError:
            lines = []
        return lines[-1] if lines else "Jarvis stopped before he was ready."

    @Property("QVariantMap", notify=news)
    def status(self) -> dict:
        return self._news

    @Slot(bool)
    def visibleNow(self, visible: bool) -> None:
        """Nobody has to look at his state while the window is hidden."""
        self._timer.start() if visible else self._timer.stop()

    @Slot(str)
    def start(self, _: str = "") -> None:
        if self._news.get("running") or self._starting:
            return
        first = not background.KNOWN.exists()
        if not self._try(lambda: setattr(self, "_keeper", background.start())):
            return
        self._starting, self._asked, self._coming = True, time.monotonic(), True
        if first:
            self.said.emit("He runs in the background now, also after a restart of your PC. You can change that on the Home page.")
        self._look()

    @Slot()
    def stop(self) -> None:
        background.stop()
        self._asked, self._coming = time.monotonic(), False

    @Slot()
    def closeAll(self) -> None:
        """Turn him off and close this window. He still starts with the PC, if that is on."""
        background.close_all()
        QGuiApplication.quit()

    @Slot()
    def toggleMute(self) -> None:
        mute.press_mute()

    @Slot(bool)
    def gaming(self, wanted: bool) -> None:
        mute.switch_running("gaming" if wanted else "normal")

    # ---- running another part of the program without freezing the window

    def _run(self, words: list[str], done, each_line=None) -> QProcess:
        job = QProcess(self)
        surroundings = QProcessEnvironment()
        for name, value in (places.environment() | {"GIT_TERMINAL_PROMPT": "0"}).items():
            surroundings.insert(name, value)
        job.setProcessEnvironment(surroundings)
        job.setWorkingDirectory(str(Path.home()))
        job.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self._jobs.add(job)

        def finished(*_) -> None:
            if job in self._jobs:
                self._jobs.discard(job)
                done(job.exitCode() == 0 and job.error() != QProcess.ProcessError.FailedToStart, bytes(job.readAll()).decode(errors="replace").strip())
                job.deleteLater()

        def lines() -> None:
            while job.canReadLine():
                each_line(bytes(job.readLine()).decode(errors="replace").strip())

        if each_line:
            job.readyRead.connect(lines)
        job.finished.connect(finished)
        job.errorOccurred.connect(lambda error: finished() if error == QProcess.ProcessError.FailedToStart else None)
        program, *rest = places.command(*words)
        job.start(program, rest)
        return job

    @Slot(str)
    def command(self, text: str) -> None:
        if text.strip():
            self._run(["do", "--", text.strip()], lambda _, answer: self.answered.emit(text.strip(), answer or "Done."))

    @Slot(str, result=bool)
    def tell(self, text: str) -> bool:
        """Send something to the running Jarvis, as if it was said. He remembers what you talked about."""
        try:
            return bool(text.strip()) and chat.send(text)
        except OSError as error:
            self.said.emit(f"I couldn't send that: {error}")
            return False

    @Property("QVariantList", notify=news)
    def talk(self) -> list:
        """What was said since he started. An answer that is still being written is in the status."""
        return chat.read() if self._news.get("running") else []

    @Slot()
    def update(self) -> None:
        self._run(["update"], lambda worked, text: self._after_update(worked, text))

    @Slot()
    def undoUpdate(self) -> None:
        self._run(["update", "--undo"], lambda worked, text: self._after_update(worked, text))

    def _after_update(self, worked: bool, text: str) -> None:
        self.updated.emit(worked, text.splitlines()[-1] if text else "That didn't work.")
        self.changed.emit()

    @Slot(QUrl)
    def saveBackup(self, file: QUrl) -> None:
        path = Path(file.toLocalFile())
        self._try(lambda: backup.save(path if path.suffix.lower() == ".zip" else path.with_name(path.name + ".zip")))

    @Slot(QUrl)
    def loadBackup(self, file: QUrl) -> None:
        self._swap(lambda: backup.load(Path(file.toLocalFile())))

    @Slot()
    def undoBackup(self) -> None:
        self._swap(backup.undo)

    @Property(bool, notify=changed)
    def canUndoBackup(self) -> bool:
        return backup.undo_possible()

    def _swap(self, do) -> None:
        """Change his files while he is off, because he would write over them, and turn him on again."""
        was_on = self._news.get("running")
        if was_on:
            mute.stop_running()
            time.sleep(0.5)
        self._try(do)
        if was_on:
            self.start()

    @Slot()
    def restart(self) -> None:
        """Start the newest version: of the listener, if he was on, and of this window."""
        was_on = self._news.get("running")
        if was_on:
            mute.stop_running()
        if WINDOWS:
            from ..windows.places import start_again

            start_again(["on"] if was_on else None, ["app"])
            QGuiApplication.quit()
            return
        words = " ".join(f"'{w}'" for w in places.command("on"))
        window = " ".join(f"'{w}'" for w in places.command("app"))
        subprocess.Popen(
            ["sh", "-c", f"sleep 1.5; {f'{words} >/dev/null 2>&1 &' if was_on else ''} exec {window}"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True, env=places.environment(), cwd=Path.home(),
        )  # fmt: skip
        QGuiApplication.quit()

    # ---- settings

    def _try(self, do) -> bool:
        try:
            text = do()
        except (RuntimeError, OSError) as error:
            self.said.emit(str(error))
            self.changed.emit()  # back to what it was
            return False
        if isinstance(text, str):
            self.said.emit(text)
        self.changed.emit()
        return True

    @Property("QVariantList", notify=changed)
    def pages(self) -> list:
        try:
            return settings.pages()
        except RuntimeError as error:
            problem = str(error)
            QTimer.singleShot(0, lambda: self.said.emit(problem))
            return []

    @Property(str, notify=changed)
    def theme(self) -> str:
        try:
            return settings.theme()
        except RuntimeError:
            return "tenna"

    @Property(str, notify=changed)
    def themeInstructions(self) -> str:
        """How the theme makes him act, unless the user picked something else."""
        try:
            now = usual_personality()
        except RuntimeError:
            now = CLASSIC
        return next((f"Act like {t.acts_like}." for t in THEMES.values() if t.personality == now), f"You picked your own: {now.name}.")

    @Property("QVariantMap", notify=changed)
    def pictures(self) -> dict:
        return poses.poses()

    @Slot(str, "QVariant")
    def set(self, name: str, value: object) -> None:
        if isinstance(value, bool):
            value = str(value).lower()
        elif isinstance(value, float):
            value = f"{value:.2f}"
        if self._try(lambda: set_setting(name, str(value).strip()) and None) and name == "graphics_card":
            self.checkBrain()  # the switch alone can't put it on the card, so say where it really runs

    @Slot(str, "QVariant")
    def arrange(self, name: str, value: object) -> None:
        """His spot or size on the screen. He shows it right away, if he is on."""
        self.set(name, value)
        if load_config().get("screen", {}).get("animated") is not True:
            self.set("animated", True)
            self.said.emit("I also turned on \"Show him on the screen\". Without it, his messages are your desktop's own notifications.")
        mute.switch_running("look")

    @Slot(str)
    def becomes(self, theme: str) -> None:
        """The whole theme: his look, his voice and his character."""
        self._try(lambda: become(theme))

    @Slot(str, result="QVariantList")
    def table(self, section: str) -> list:
        """The user's own words for things, as rows of a name and what it stands for."""
        try:
            entries = routines.routines() if section == "routines" else load_config().get(section, {}) if section in TABLES else {}
        except RuntimeError:
            return []
        return [[name, value if isinstance(value, str) else ", ".join(map(str, value))] for name, value in entries.items()]

    @Slot(str, str, str)
    def saveRow(self, section: str, name: str, words: str) -> None:
        steps = [w.strip() for w in words.split(",") if w.strip()]
        name = " ".join(name.replace('"', "").replace("\\", "").split())
        if section in TABLES and name and steps:
            self._try(lambda: routines.save(section, name, steps))

    @Slot(str, str)
    def removeRow(self, section: str, name: str) -> None:
        # An empty list turns off a routine that he knows by himself.
        if section in TABLES:
            self._try(lambda: routines.save(section, name, [] if section == "routines" and name in routines.DEFAULTS else None))

    @Slot()
    def openConfig(self) -> None:
        self._try(edit_config)

    @Slot()
    def openPlugins(self) -> None:
        self._try(lambda: open_path(str(plugins.make_folder())))

    # ---- his own sounds and pictures

    @Slot(QUrl)
    def useSounds(self, file: QUrl) -> None:
        self._try(lambda: blips.install(Path(file.toLocalFile())))

    @Slot(QUrl)
    def usePictures(self, file: QUrl) -> None:
        self._try(lambda: self._look_again(poses.install(Path(file.toLocalFile()))))

    @Slot()
    def usualSounds(self) -> None:
        self._try(blips.remove)

    @Slot()
    def usualPictures(self) -> None:
        self._try(lambda: self._look_again(poses.remove()))

    @staticmethod
    def _look_again(text: str) -> str:
        if CONFIG.exists():
            CONFIG.touch()  # so a running Jarvis looks again with the next command
        return text

    # ---- memory and brain

    @Property("QVariantList", notify=learned)
    def facts(self) -> list:
        return [fact["fact"] for fact in self._memory.all()]

    @Property("QVariantList", notify=learned)
    def chatNotes(self) -> list:
        """What he only remembers during this chat."""
        return [fact["fact"] for fact in self._chat.all()]

    @Slot(str)
    def remember(self, fact: str) -> None:
        if fact.strip():
            self._try(lambda: self._memory.add(fact.strip(), told=True) and None)
            self._look()

    @Slot(int, str)
    def forget(self, place: int, fact: str) -> None:
        self._forget(self._memory, place, fact)

    @Slot(int, str)
    def forgetNote(self, place: int, fact: str) -> None:
        self._forget(self._chat, place, fact)

    @Slot(int, str)
    def keepNote(self, place: int, fact: str) -> None:
        """Make something from this chat an important memory."""
        self._memory.add(fact, told=True)
        self._forget(self._chat, place, fact)

    def _forget(self, memory: Memory, place: int, fact: str) -> None:
        facts = memory.all()
        if place < len(facts) and facts[place]["fact"] == fact:  # he may have learned something since the list was drawn
            memory.remove(place + 1)
        self._look()

    @Property(str, notify=changed)
    def season(self) -> str:
        return seasons.now()

    @Property(str, notify=changed)
    def seasonSign(self) -> str:
        return seasons.SEASONS[seasons.now()].sign if seasons.now() else ""

    @Property(str, notify=changed)
    def seasonLine(self) -> str:
        """What is near, such as "Christmas is tomorrow."."""
        return seasons.countdown()

    @Property(str, notify=changed)
    def seasonName(self) -> str:
        return seasons.SEASONS[seasons.now()].title if seasons.now() else ""

    @Slot(result=str)
    def seasonJoke(self) -> str:
        return seasons.joke(seasons.now() or seasons.season_of(date.today()))

    @Property(str, notify=changed)
    def brain(self) -> str:
        return saved_model() or ""

    def _look_at_card(self) -> None:
        from ..brain_setup import graphics_memory, other_card_memory, smarter

        self._smarter = smarter(graphics_memory() or other_card_memory())
        self.changed.emit()

    @Property(bool, notify=changed)
    def smarterBrain(self) -> bool:
        """Whether the card has room for a better one."""
        return self._smarter and "9b" not in self.brain

    @Slot()
    def setUpBrain(self) -> None:
        """Installing needs a password and a few answers, so it happens in a terminal."""
        import shutil

        if WINDOWS:
            if self.brain:
                from ..windows.places import in_terminal

                in_terminal("brain")
            else:
                self.setUp()
            return
        terminal = next((t for t in TERMINALS if shutil.which(t[0])), None)
        if not terminal:
            self.said.emit("I found no terminal. Open one and run: jarvis brain")
            return
        words = " ".join(f"'{w}'" for w in places.command("brain"))
        open_detached([*terminal, "sh", "-c", f"{words}; echo; echo 'You can close this window.'; read _"])

    @Property(bool, notify=changed)
    def needsSetup(self) -> bool:
        """On Windows one button gets everything. On Linux that needs a password, so it happens in a terminal."""
        if not WINDOWS or self.brain:
            return False
        from ..windows.set_up import DONE

        return not DONE.exists()

    @Property("QVariantMap", notify=setupNews)
    def setup(self) -> dict:
        return self._setup

    def _setup_is(self, **news: object) -> None:
        self._setup = self._setup | news
        self.setupNews.emit()

    @Slot()
    def setUp(self) -> None:
        if self._setup["running"]:
            return
        last = ""

        def line(text: str) -> None:
            nonlocal last
            part, tab, words = text.partition("\t")
            if tab and part.replace(".", "", 1).isdigit():
                self._setup_is(part=float(part), text=words)
            elif part == "pc":
                self._setup_is(pc=words)
            elif text:
                last = text

        def done(worked: bool, rest: str) -> None:
            problem = "" if worked else (rest.splitlines() or [last])[-1] or "The setup stopped early."
            self._setup_is(running=False, problem=problem)
            self.changed.emit()
            if worked:
                mute.stop_running()  # he only finds his brain when he starts
                self._start_again = self._test_next = True

        self._setup_is(running=True, part=0.0, text="Getting ready...", problem="")
        self._run(["get-ready"], done, line)

    # ---- a quick test: does he hear his name, and does the user hear him?

    @Property(str, notify=testNews)
    def test(self) -> str:
        """The step: "name", "muted", "quiet", "unclear", "gone", "sound" while he makes one, "heard" for the question, "silent" or "done"."""
        return self._test

    def _test_is(self, step: str) -> None:
        if step != self._test:
            self._test = step
            self.testNews.emit()

    @Slot()
    def startTest(self) -> None:
        self._test_began, self._spoke = time.time(), False
        self._test_is("name")

    @Slot()
    def endTest(self) -> None:
        self._test_is("")

    def _go_on_testing(self, now: dict) -> None:
        """Look at what he is doing. The microphone part passes as soon as he wakes up."""
        if self._test_next and now.get("ready"):
            self._test_next = False
            self.startTest()
        if self._test not in ("name", "muted", "quiet", "unclear", "gone"):
            return
        if not now["running"]:
            if not now["starting"]:
                self._test_is("gone")
        elif now.get("muted"):
            self._test_is("muted")
        elif now.get("mode") == "listening":
            self._spoke = True
            self._test_is("name")
        elif self._spoke:  # he heard his name, and is done with whatever was said after it
            if now.get("mode") != "thinking":
                self.playSound()
        elif self._test in ("muted", "gone"):
            self.startTest()
        elif time.time() - self._test_began > 12:
            self._test_is("unclear" if now.get("sound", 0) > self._test_began else "quiet")

    @Slot()
    def playSound(self) -> None:
        def done(worked: bool, words: str) -> None:
            if self._test == "sound":
                self._test_is("heard" if worked else "silent")
                if not worked and words:
                    self.said.emit(words.splitlines()[-1])

        self._test_is("sound")
        self._run(["test-sound"], done)

    # ---- reading a few sentences, so he learns the user's voice

    @Property("QVariantMap", notify=readingNews)
    def reading(self) -> dict:
        """The step: "", "wait", "say" with a sentence, "got" while he thinks about it, "done" or "problem"."""
        return self._reading

    @Property(str, notify=readingNews)
    def voiceKnown(self) -> str:
        """What the last check found, or "" before the first one."""
        found = own_voice.known()
        return f"He learned your voice on {found['when']}: {found['right']} of {found['of']} sentences completely right." if {"when", "right", "of"} <= found.keys() else ""

    @Slot()
    def readToHim(self) -> None:
        if self._reader:
            return

        def line(text: str) -> None:
            kind, *rest = text.split("\t")
            if kind == "say" and len(rest) >= 3:
                self._reading_is(step="say", number=int(rest[0]), of=int(rest[1]), sentence=rest[2], again=rest[3:] == ["again"])
            elif kind == "got":
                self._reading_is(step="got")
            elif kind in ("wait", "done", "problem") and rest:
                self._reading_is(step=kind, text=rest[0])

        def done(worked: bool, rest: str) -> None:
            self._reader = None
            for text in rest.splitlines():
                line(text)
            if self._reading["step"] not in ("", "done", "problem"):
                self._reading_is(step="problem", text=(rest.splitlines() or ["The check stopped early. Try it once more."])[-1])

        self._reading_is(step="wait", text="Getting ready...")
        self._reader = self._run(["my-voice"], done, line)

    def _reading_is(self, **news: object) -> None:
        self._reading = {**self._reading, **news}
        self.readingNews.emit()

    @Slot()
    def endReading(self) -> None:
        self._reading_is(step="")
        if self._reader:
            self._reader.closeWriteChannel()  # the check stops, and he listens again

    @Slot()
    def forgetVoice(self) -> None:
        own_voice.forget()
        self._reading_is(step="")

    def leave(self) -> None:
        """The window closes. This ends the check, so he listens again right away."""
        if self._reader:
            self._reader.closeWriteChannel()
            self._reader.waitForFinished(5000)

    @Slot(bool)
    def heardIt(self, yes: bool) -> None:
        self._test_is("done" if yes else "silent")

    @Slot(str)
    def openSoundSettings(self, page: str) -> None:
        if WINDOWS:
            QDesktopServices.openUrl(QUrl("ms-settings:privacy-microphone" if page == "allow" else "ms-settings:sound"))
        else:
            open_detached(["systemsettings", "kcm_pulseaudio"])

    @Property(bool, notify=changed)
    def asksHowToAct(self) -> bool:
        """Once, as soon as he has a brain that can follow it."""
        try:
            return bool(self.brain) and not ASKED.exists() and not load_config().get("brain", {}).get("instructions")
        except RuntimeError:
            return False

    @Slot(str)
    def actLike(self, words: str) -> None:
        """What the user typed, or nothing if he is fine as he is."""

        def keep() -> str | None:
            if wanted:
                set_setting("instructions", wanted)
            ASKED.parent.mkdir(parents=True, exist_ok=True)
            ASKED.touch()
            return "Got it. He does that from your next command. You can change it on the Personality page." if wanted else None

        wanted = " ".join(words.split())
        self._try(keep)

    @Slot()
    def skipSetup(self) -> None:
        from ..windows.set_up import DONE

        DONE.parent.mkdir(parents=True, exist_ok=True)
        DONE.touch()
        self.changed.emit()

    @Property(str, notify=changed)
    def brainCheck(self) -> str:
        return self._brain_check

    @Slot()
    def checkBrain(self) -> None:
        """Ask the brain something, and see whether it runs on the graphics card."""
        if not self.brain or self._checking:
            self._check_again = self._checking
            return

        def done(_, answer: str) -> None:
            self._checking = False
            if self._check_again:  # the switch was flipped once more in the meantime
                self._check_again = False
                self.checkBrain()
                return
            self._brain_check = answer.splitlines()[-1] if answer else "I couldn't check the brain."
            self.changed.emit()

        self._checking, self._brain_check = True, "Checking where the brain runs..."
        self.changed.emit()
        self._run(["do", "--", "how is your brain"], done)

    @Slot()
    def brainOff(self) -> None:
        self._try(lambda: SAVED.unlink(missing_ok=True))

    # ---- the app

    @Property(str, constant=True)
    def version(self) -> str:
        return version()

    @Property(bool, notify=changed)
    def canUndo(self) -> bool:
        return undo_possible()

    @Property(bool, notify=changed)
    def inMenu(self) -> bool:
        return places.in_menu()

    @Slot()
    def addToMenu(self) -> None:
        self._try(places.add_to_menu)

    @Property(bool, notify=changed)
    def startsWithPc(self) -> bool:
        return background.starts_with_pc()

    @Slot(bool)
    def startWithPc(self, wanted: bool) -> None:
        self._try(lambda: background.start_with_pc(wanted))

    # ---- are all of his parts working?

    @Property("QVariantList", notify=changed)
    def checks(self) -> list:
        return self._checks

    @Property(bool, notify=changed)
    def lookingAround(self) -> bool:
        return self._looking_around

    @Slot()
    def checkAll(self) -> None:
        if self._looking_around:
            return

        def done(_, words: str) -> None:
            rows = [line.split("\t") for line in words.splitlines()]
            self._checks = [{"state": r[0], "part": r[1], "text": r[2]} for r in rows if len(r) == 3 and r[0] in ("ok", "warning", "broken")]
            self._looking_around = False
            if not self._checks:
                self.said.emit("The check didn't work. " + (words.splitlines() or [""])[-1])
            self.changed.emit()

        self._looking_around, self._checks = True, []
        self.changed.emit()
        self._run(["check", "--lines"], done)

    @Slot()
    def saveOdd(self) -> None:
        self._try(lambda: "Saved the last messages as odd." if odd.save() else "There is nothing to save yet.")

    @Slot()
    def copyOdd(self) -> None:
        if text := odd.take():
            QGuiApplication.clipboard().setText(text)
            self.said.emit("Copied. Now paste it with Ctrl+V. Look through it first, in case something private is in there.")
        self.changed.emit()

    @Property(int, notify=news)
    def oddChats(self) -> int:
        return odd.count()

    @Slot(result=str)
    def past(self) -> str:
        return history.recent(60)

    @Slot(str)
    def openPage(self, address: str) -> None:
        QDesktopServices.openUrl(QUrl(address))


def run() -> int:
    app = QGuiApplication(sys.argv[:1])
    app.setApplicationName("Jarvis")
    app.setDesktopFileName(places.ID)
    app.setWindowIcon(QIcon(str(HERE / "icon.svg")))
    bridge = Bridge()
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("jarvis", bridge)
    engine.rootContext().setContextProperty("startPage", int(os.environ.get("JARVIS_PAGE", "0")))
    engine.load(QUrl.fromLocalFile(str(HERE / "Main.qml")))
    if not engine.rootObjects():
        return 1
    code = app.exec()
    bridge.leave()
    del engine  # before the bridge that it still talks to
    return code
