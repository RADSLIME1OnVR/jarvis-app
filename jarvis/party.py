"""Games to play by voice: trivia, would you rather, 20 questions and guess my number. The questions are written here, so they are right."""

import difflib
import random
import re
import time

from .apps import normalize
from .commands import COMMAND, Reply, strip_wake_word

PATIENCE = 180  # seconds without a word before a game is over
ROUND = 10  # trivia questions
TRIES = 20

# question | right answers, the first one is said aloud
TRIVIA = {
    "games": """What color is the ghost Blinky in Pac-Man? | red
Which company made the first PlayStation? | Sony
What is the name of the princess Mario usually saves? | Princess Peach | peach
Which game has creepers, endermen and a dragon in the End? | Minecraft
What is the name of the hero you play in The Legend of Zelda? | Link
What kind of animal is Sonic? | a hedgehog | hedgehog
Which company makes the Xbox? | Microsoft
What is the name of the company behind Steam? | Valve
In Portal, what dessert are you promised? | cake | the cake
How many blocks is one Tetris piece made of? | four | 4
What material do you need to mine obsidian in Minecraft? | diamond | a diamond pickaxe | netherite
What is the name of Mario's brother? | Luigi
Which Pokemon has number 25 in the Pokedex? | Pikachu
In Among Us, what is the bad guy called? | the impostor | impostor | imposter
What is the name of Papyrus's brother in Undertale? | Sans
Which game made the Battle Bus famous? | Fortnite
What is the name of the Master Chief's helper made of light in Halo? | Cortana
What is the last boss of Terraria called? | the Moon Lord | moon lord
In which game do you catch crabs, plant parsnips and move into your grandfather's farm? | Stardew Valley
What year did Minecraft officially leave its beta? | 2011""",
    "space": """Which planet is the biggest in our solar system? | Jupiter
Which planet is closest to the sun? | Mercury
Which planet is called the red planet? | Mars
Who was the first person on the moon? | Neil Armstrong | armstrong
How many planets does our solar system have? | eight | 8
What is the name of our galaxy? | the Milky Way | milky way
Which planet is famous for its big rings? | Saturn
What is the closest star to Earth? | the sun | sun
What force keeps the planets going around the sun? | gravity
Which planet is the hottest? | Venus""",
    "animals": """What is the fastest animal on land? | the cheetah | cheetah
What is the largest animal in the world? | the blue whale | blue whale
How many legs does a spider have? | eight | 8
How many hearts does an octopus have? | three | 3
What is a baby kangaroo called? | a joey | joey
Which bird can fly backwards? | the hummingbird | hummingbird
What is the tallest animal? | the giraffe | giraffe
Which mammal can really fly? | the bat | bat | bats
What do pandas mostly eat? | bamboo
What is a group of lions called? | a pride | pride
Which black and white bird can't fly but swims very well? | the penguin | penguin""",
    "general": """What is the capital of France? | Paris
What is the capital of Japan? | Tokyo
What is the capital of Australia? | Canberra
Which ocean is the biggest? | the Pacific | pacific | pacific ocean
What is the longest river in Africa? | the Nile | nile | nile river
How many sides does a hexagon have? | six | 6
What gas do plants take in from the air? | carbon dioxide | co2
What is the hardest natural material? | diamond
Who painted the Mona Lisa? | Leonardo da Vinci | da vinci | leonardo
How many bones does a grown person have? | 206 | two hundred six | two hundred and six
What is the chemical symbol for gold? | A U | au
In which country are the pyramids of Giza? | Egypt
What is the smallest country in the world? | Vatican City | the vatican | vatican
How many minutes are in a day? | 1440 | fourteen hundred forty | one thousand four hundred forty | 1,440
What is H2O better known as? | water
Which language has the most native speakers? | Mandarin Chinese | mandarin | chinese
Who wrote Romeo and Juliet? | William Shakespeare | shakespeare
How many continents are there? | seven | 7
What is the tallest mountain above the sea? | Mount Everest | everest
At how many degrees Celsius does water boil at sea level? | 100 | one hundred | a hundred
What is the square root of 144? | twelve | 12
In what year did the Titanic sink? | 1912
What do you call a word that is the same backwards? | a palindrome | palindrome""",
    "movies": """What is the name of the butler who inspired Tony Stark's computer? | Jarvis | edwin jarvis
Which metal is Wolverine's skeleton covered with? | adamantium
What is the name of the wizard school in Harry Potter? | Hogwarts
What kind of fish is Nemo? | a clownfish | clownfish | clown fish
What is the name of the cowboy in Toy Story? | Woody
Who is Luke Skywalker's father? | Darth Vader | vader | anakin | anakin skywalker
What is the name of the green ogre who lives in a swamp? | Shrek
What is Batman's real name? | Bruce Wayne
Which film has a park full of living dinosaurs? | Jurassic Park
What is Spider-Man's real name? | Peter Parker
What is the name of Thor's hammer? | Mjolnir | mjolnir | meow meow | miller near | mule near
What is the name of the snowman in Frozen? | Olaf""",
}
THEMES = {"game": "games", "gaming": "games", "video game": "games", "video games": "games", "animal": "animals", "film": "movies", "films": "movies", "movie": "movies", "planets": "space", "general knowledge": "general"}
RATHER = """be able to fly, but only as fast as you walk | run as fast as a car, but only backwards
never lag again | never see a loading screen again
only play one game for the rest of your life | play every game, but each one only once
have a pet dragon the size of a cat | have a pet cat the size of a dragon
always know when someone is lying | always get away with lying
fight one horse-sized duck | fight a hundred duck-sized horses
live in the world of Minecraft | live in the world of Pokemon
have no internet for a month | have no music for a year
be able to pause time | be able to rewind ten seconds
talk to animals | speak every language
be invisible whenever you want | read minds, but never switch it off
have a robot that cleans | have a robot that does your homework, but gets only B's
go to space once | go anywhere on Earth for free forever
always have a full battery | always have a full fridge
win every game, but nobody believes you | lose every game, but everybody thinks you're the best
have legs as long as your fingers | have fingers as long as your legs
eat pizza at every meal | never eat pizza again
be the hero nobody knows | be the villain everybody loves
explore the deep sea | explore a new planet
have a theme song that plays when you walk in | have a narrator who tells everyone what you do
always be ten minutes late | always be two hours early
sleep only one hour a night and never be tired | sleep ten hours and dream any dream you want""".splitlines()
SECRETS = "a cat, a dog, an elephant, a penguin, a shark, a spider, a horse, a dolphin, a pizza, an apple, a banana, an ice cream, a sandwich, a car, a bicycle, an airplane, a train, a rocket, a submarine, a computer, a keyboard, a phone, a television, a camera, a guitar, a piano, a drum, a book, a pencil, a pair of scissors, a chair, a bed, a lamp, a clock, an umbrella, a hammer, a key, a football, a skateboard, a snowman, a castle, a volcano, the moon, a tree, a cactus, a toothbrush, a fridge, a backpack".split(", ")

_PLAY = r"(?:(?:let s|lets|can we|can you|i want to|wanna|do you want to|start|play|begin|give me|ask me|quiz me|a|an|some|another|game|round|of|with|do) )*"
START = {
    "trivia": re.compile(rf"^{_PLAY}(?:trivia|quiz)(?: game| questions?| night)?(?: (?:about|on|with) (?P<theme>.+))?$|^{_PLAY}(?P<before>games?|gaming|video games?|space|animals?|movies?|films?|general knowledge) (?:trivia|quiz)$"),
    "rather": re.compile(rf"^{_PLAY}would you rather(?: questions?)?$"),
    "twenty": re.compile(rf"^{_PLAY}(?:20|twenty) questions$"),
    "number": re.compile(rf"^{_PLAY}guess (?:my|the|your|a) number$|^{_PLAY}(?:the )?number (?:guessing )?game$"),
}
WHAT = re.compile(r"^(?:what|which) games can (?:we|you|i) play(?: together| with (?:you|me))?$|^(?:let s|lets|can we|i want to) play (?:a|some) (?:voice )?games?(?: together| with (?:you|me))?$|^play a game with me$")
STOP = re.compile(r"^(?:i m done|im done|(?:stop|end|quit|exit|cancel)(?: (?:the|this|playing|playing the))?(?: (?:game|trivia|quiz))?|stop playing|enough|no more|i (?:want to|wanna) stop|that s enough|thats enough|game over)$")
PASS = re.compile(r"^(?:i (?:do not|don t|dont) know|idk|no idea|no clue|skip(?: (?:it|this|that|this one|that one))?|pass|i give up|give up|next(?: one| question)?|tell me|what (?:is|was) (?:it|the answer))$")
AGAIN = re.compile(r"^(?:yes|yeah|yep|sure|another(?: one)?|again|one more|ok(?:ay)?|next(?: one)?|go on|more)(?: please)?$")

_game: dict | None = None


def is_on() -> bool:
    return _game is not None and time.monotonic() - _game["at"] < PATIENCE


def stop() -> str:
    """End the game, and say how it went."""
    global _game
    game, _game = _game, None
    if game and game["kind"] in ("trivia", "quiz") and game["asked"] > 1:
        done = game["asked"] - 1
        return f"Good game. You got {game['right']} out of {done}."
    return "Good game."


def _questions(theme: str) -> list[list[str]]:
    lists = [TRIVIA[theme]] if theme else TRIVIA.values()
    return [[part.strip() for part in line.split(" | ")] for block in lists for line in block.splitlines()]


def _start(kind: str, theme: str, brain) -> Reply:
    global _game
    _game = {"kind": kind, "at": time.monotonic()}
    if kind == "trivia":
        theme = THEMES.get(theme, theme)
        intro = "Trivia time."
        if theme and theme not in TRIVIA:
            intro, theme = f"I only know trivia about {', '.join(list(TRIVIA)[:-1])} and {list(TRIVIA)[-1]}, so here is a mix.", ""
        questions = _questions(theme)
        _game |= {"left": random.sample(questions, min(ROUND, len(questions))), "right": 0, "asked": 0}
        return Reply(f"{intro} {_next()}", chat=True)
    if kind == "rather":
        _game |= {"left": random.sample(RATHER, len(RATHER)), "again": False}
        return Reply(_rather(), chat=True)
    if kind == "number":
        _game |= {"secret": random.randint(1, 100), "tries": 0}
        return Reply("I have a number from 1 to 100. What's your guess?", chat=True)
    if brain is None:
        _game = None
        return Reply("I need my brain for that one. Set it up on the Brain page of my app, or say: let's play trivia.", chat=True)
    _game |= {"secret": random.choice(SECRETS), "tries": 0}
    return Reply("I'm thinking of something. You have 20 questions that I can answer with yes or no. What's your first one?", chat=True)


def _next() -> str:
    _game["asked"] += 1
    return f"Question {_game['asked']}: {_game['left'][0][0]}"


def _same(said: str, answers: list[str]) -> bool:
    said = re.sub(r"^(?:(?:is it|it s|its|it is|that s|thats|i think|i would say|i d say|maybe|probably|um|uh|the answer is|is that|a|an|the) )+", "", said)
    for answer in map(normalize, answers):
        bare = re.sub(r"^(?:a|an|the) ", "", answer)
        if said == bare or re.search(rf"\b{re.escape(bare)}\b", said) and len(said.split()) <= len(bare.split()) + 4:
            return True
        if len(bare) > 4 and not bare.isdigit() and difflib.SequenceMatcher(None, said, bare).ratio() >= 0.8:  # heard a little differently
            return True
    return False


def _trivia(said: str) -> Reply | None:
    question, *answers = _game["left"][0]
    if _same(said, answers):
        _game["right"] += 1
        words = random.choice(("Correct.", "That's right.", "Yes.", "Exactly."))
    elif PASS.match(said):
        words = f"It's {answers[0]}."
    elif COMMAND.match(said):
        return None  # something else than the game
    else:
        words = f"{random.choice(('Nope.', 'Not quite.', 'Sadly not.'))} It's {answers[0]}."
    _game["left"].pop(0)
    if _game["left"]:
        return Reply(f"{words} {_next()}", chat=True)
    right, asked = _game["right"], _game["asked"]
    stop()
    verdict = "A perfect score!" if right == asked else "Well played." if right >= asked / 2 else "Better luck next time."
    return Reply(f"{words} That was the last one. You got {right} out of {asked}. {verdict}", chat=True)


def _rather() -> str:
    _game["now"] = [side.strip() for side in _game["left"].pop().split(" | ")]
    return f"Would you rather {_game['now'][0]}, or {_game['now'][1]}?"


def _rathered(said: str) -> Reply | None:
    if COMMAND.match(said) and not AGAIN.match(said):
        return None
    if not _game["left"]:
        return Reply(stop(), chat=True)
    if PASS.match(said):
        return Reply(_rather(), chat=True)
    mine = random.choice(_game["now"])
    return Reply(f"I'd {mine}. {random.choice(('Next one.', 'Another one.', 'How about this.'))} {_rather()}", chat=True)


def _number(said: str) -> Reply | None:
    from .timers import _number as number

    found = re.search(r"\d+", said)
    guess = int(found[0]) if found else next((n for size in (3, 2, 1) for i in range(len(said.split())) if (n := number(" ".join(said.split()[i : i + size])))), None)
    secret = _game["secret"]
    if guess is None:
        if PASS.match(said):
            stop()
            return Reply(f"It was {secret}.", chat=True)
        return None
    _game["tries"] += 1
    if guess == secret:
        tries = _game["tries"]
        stop()
        return Reply(f"Yes, {secret}! You needed {tries} {'try' if tries == 1 else 'tries'}.", chat=True)
    return Reply(f"{'Higher' if guess < secret else 'Lower'} than {guess:g}. What's your next guess?", chat=True)


def _twenty(said: str, brain) -> Reply | None:
    secret = _game["secret"]
    bare = re.sub(r"^(?:a pair of|a|an|the) ", "", secret)
    if PASS.match(said):
        stop()
        return Reply(f"It was {secret}.", chat=True)
    if re.search(rf"\b{re.escape(bare)}\b", said):
        tries = _game["tries"] + 1
        stop()
        return Reply(f"Yes, it's {secret}! You needed {tries} {'question' if tries == 1 else 'questions'}.", chat=True)
    if brain is None or COMMAND.match(said):
        return None
    _game["tries"] += 1
    left = TRIES - _game["tries"]
    answer = brain.yes_or_no(secret, said)
    if left <= 0:
        stop()
        return Reply(f"{answer} That was your last question. It was {secret}.", chat=True)
    count = f" {left} left." if left % 5 == 0 or left < 4 else ""
    return Reply(f"{answer}{count} What else?", chat=True)


def handle_party(text: str, brain) -> Reply | None:
    global _game
    said = normalize(strip_wake_word(text) or text)
    if WHAT.match(said):
        return Reply("We can play trivia, would you rather, 20 questions, or guess my number. Which one?", chat=True)
    for kind, pattern in START.items():
        if found := pattern.match(said):
            groups = found.groupdict()
            return _start(kind, groups.get("theme") or groups.get("before") or "", brain)
    if not is_on():
        _game = None
        return None
    _game["at"] = time.monotonic()
    if STOP.match(said):
        return Reply(stop(), chat=True)
    if _game["kind"] == "trivia":
        return _trivia(said)
    if _game["kind"] == "quiz":
        from .quiz import answered

        return answered(said, brain)
    if _game["kind"] == "rather":
        return _rathered(said)
    return _number(said) if _game["kind"] == "number" else _twenty(said, brain)
