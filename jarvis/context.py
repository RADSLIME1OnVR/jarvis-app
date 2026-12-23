"""`jarvis context`: everything Jarvis knows about the user, in one place."""

from .apps import load_config
from .memory import MOST, ChatMemory, Memory, to_user


def report(memory: Memory) -> str:
    config = load_config()
    voice, brain = config.get("voice", {}), config.get("brain", {})
    place = ", ".join(str(brain[key]) for key in ("city", "state") if brain.get(key))
    settings = [
        ("Your name", voice.get("name")),
        ("Where you live", place),
        ("His personality", voice.get("personality")),
        ("Your instructions", brain.get("instructions")),
        ("His ending line", voice.get("ending")),
    ]
    lines = ["What Jarvis knows about you", "", "From your settings (change them with: jarvis config)"]
    lines += [f"  {name}: {' '.join(str(value).split())}" for name, value in settings if value] or ["  Nothing yet."]

    numbered = list(enumerate(memory.all(), 1))
    learning = brain.get("learn") is not False
    for title, told, empty in (
        ("Important memories you told him", True, 'Nothing yet. Say: "Jarvis, remember that my favorite game is Terraria."'),
        ("Important memories he picked up from your chats", False, "Nothing yet." if learning else "Nothing. Learning from chats is turned off."),
    ):
        lines += ["", title]
        lines += [f"  {n}. {_sentence(f['fact'])}  ({f.get('day', '?')})" for n, f in numbered if bool(f.get("told")) == told] or [f"  {empty}"]

    lines += ["", "Temporary, from the chat of right now", *([f"  {_sentence(f['fact'])}" for f in ChatMemory().all()] or ["  Nothing right now."])]
    lines += ["", f"{len(numbered)} of {MOST} important memories used. They are kept in {memory.file}"]
    if numbered:
        lines += ["To remove one: jarvis context forget 1", 'To remove all: say "Jarvis, forget everything."']
    lines += [f"To {'stop' if learning else 'start'} learning from chats: jarvis set learn {'false' if learning else 'true'}"]
    return "\n".join(lines)


def forget(memory: Memory, number: int) -> str:
    fact = memory.remove(number)
    return f"Forgot: {_sentence(fact)}" if fact else f"There is no number {number}. Run jarvis context to see the list."


def _sentence(fact: str) -> str:
    fact = to_user(fact)
    return fact[0].upper() + fact[1:]
