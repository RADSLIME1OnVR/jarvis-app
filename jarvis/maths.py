"""Sums and units, worked out exactly instead of guessed by the brain."""

import ast
import math
import operator
import re

from .commands import Reply
from .timers import ONES, TENS, _number

_SIGNS = [
    (r"(\d)\s*[x×]\s*(\d)", r"\1 * \2"), (r"\b(?:times|multiplied by)\b", "*"), (r"\b(?:divided by|over)\b|÷", "/"), (r"\bplus\b", "+"), (r"\bminus\b", "-"),
    (r"\bto the power of\b", "**"), (r"\bsquared\b", "**2"), (r"\bcubed\b", "**3"), (r"\bmod(?:ulo)?\b", "%"),
]  # fmt: skip
ASKED = re.compile(r"^(?:(?:so|ok|hey) )*(?:what(?:'s| is| are)|whats|how much (?:is|are)|calculate|compute|work out|solve)?\s*(?P<sum>.+?)(?: equals?| make)?$", re.IGNORECASE)
PERCENT = re.compile(r"^(?P<a>-?[\d.]+) ?(?:%|percent) (?:of|off(?: of)?) \$?(?P<b>[\d.]+)$")
WHAT_PERCENT = re.compile(r"^what (?:percent|percentage) (?:of (?P<b>[\d.]+) is (?P<a>[\d.]+)|is (?P<c>[\d.]+) (?:out )?of (?P<d>[\d.]+))$", re.IGNORECASE)
ROOT = re.compile(r"^(?:the )?(?:square )?root of (?P<n>[\d.]+)$")
_DO = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Mod: operator.mod,
    ast.USub: operator.neg, ast.UAdd: operator.pos,
}  # fmt: skip

# Each unit in the first one of its kind.
UNITS = {
    "meters": {"meter": 1, "metre": 1, "m": 1, "kilometer": 1000, "kilometre": 1000, "km": 1000, "centimeter": 0.01, "centimetre": 0.01, "cm": 0.01, "millimeter": 0.001, "mm": 0.001, "mile": 1609.344, "yard": 0.9144, "foot": 0.3048, "feet": 0.3048, "ft": 0.3048, "inch": 0.0254, "inche": 0.0254},
    "grams": {"gram": 1, "g": 1, "kilogram": 1000, "kilo": 1000, "kg": 1000, "milligram": 0.001, "mg": 0.001, "pound": 453.59237, "lb": 453.59237, "ounce": 28.349523125, "oz": 28.349523125, "tonne": 1_000_000, "stone": 6350.29318},
    "liters": {"liter": 1, "litre": 1, "l": 1, "milliliter": 0.001, "millilitre": 0.001, "ml": 0.001, "gallon": 3.785411784, "quart": 0.946352946, "pint": 0.473176473, "cup": 0.2365882365, "tablespoon": 0.01478676478, "teaspoon": 0.00492892159, "fluid ounce": 0.0295735296},
    "seconds": {"second": 1, "minute": 60, "hour": 3600, "day": 86_400, "week": 604_800, "year": 31_557_600},
    "bytes": {"byte": 1, "kilobyte": 1e3, "kb": 1e3, "megabyte": 1e6, "mb": 1e6, "gigabyte": 1e9, "gb": 1e9, "terabyte": 1e12, "tb": 1e12},
    "speed": {"mile per hour": 1.609344, "mph": 1.609344, "kilometer per hour": 1, "kilometre per hour": 1, "kph": 1, "kmh": 1, "km h": 1},
}
_AMOUNT = r"(?P<amount>-?[\d.]+|an?|half an?|(?:(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred) ?)+)"
CONVERT = [
    re.compile(rf"^(?:(?:what(?:'s| is)|whats|convert|how much is|how (?:far|long|heavy) is) )?{_AMOUNT} ?(?P<from>[a-z° ]+?) (?:in|to|into|as) (?P<to>[a-z° ]+)$", re.IGNORECASE),
    re.compile(rf"^how many (?P<to>[a-z ]+?) (?:are |is )?(?:there )?(?:are |is )?(?:in|make) {_AMOUNT} ?(?P<from>[a-z ]+)$", re.IGNORECASE),
]
HEAT = {"fahrenheit": "f", "f": "f", "celsius": "c", "c": "c", "centigrade": "c", "kelvin": "k", "k": "k"}
CALLED = {"f": "degrees Fahrenheit", "c": "degrees Celsius", "k": "kelvin"}


_WORDS = re.compile(rf"\b(?:an? hundred|one hundred|(?:{'|'.join([*TENS, *ONES])})(?:[ -](?:{'|'.join([*TENS, *ONES])}))*)\b", re.IGNORECASE)


def _digits(words: str) -> str:
    """ "fifteen per cent of eighty" becomes "15 percent of 80"."""

    def number(found: re.Match) -> str:
        said = found[0].lower().replace("-", " ")
        return "100" if said.endswith("hundred") else str(int(_number(said) or 0))

    return _WORDS.sub(number, re.sub(r"\bper cent\b", "percent", words, flags=re.IGNORECASE))


def _shown(value: float) -> str:
    if abs(value) >= 1e15 or value and abs(value) < 0.001:
        return f"{value:.3g}"
    rounded = round(value, 2 if abs(value) >= 1 else 4)
    return f"{rounded:,.0f}" if rounded == int(rounded) else f"{rounded:,}"


def _work_out(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _work_out(node.body)
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.UnaryOp) and type(node.op) in _DO:
        return _DO[type(node.op)](_work_out(node.operand))
    if isinstance(node, ast.BinOp):
        left, right = _work_out(node.left), _work_out(node.right)
        if isinstance(node.op, ast.Pow):
            if abs(right) > 100 or abs(left) > 1e6:
                raise ValueError("too big")
            return left**right
        return _DO[type(node.op)](left, right)
    raise ValueError("not a sum")


def _sum(words: str) -> str | None:
    words = re.sub(r"(?<=\d),(?=\d{3}\b)", "", words.lower().strip())
    if found := PERCENT.match(words):
        part = float(found["a"]) * float(found["b"]) / 100
        off = re.search(r"(?:%|percent) off", words)
        return _shown(float(found["b"]) - part if off else part)
    if found := ROOT.match(words):
        return _shown(math.sqrt(float(found["n"])))
    for sign, symbol in _SIGNS:
        words = re.sub(sign, symbol, words)
    # "twelve * seven": the words between the signs may be numbers
    parts = [p if re.fullmatch(r"\s*[-+*/%().\d\s]*", p) else None if (n := _number(p.strip())) is None else str(n) for p in re.split(r"(\*\*|[-+*/%()])", words)]
    if None in parts:
        return None
    words = " ".join(parts)  # type: ignore[arg-type]
    if not re.search(r"\d\s*(?:\*\*|[-+*/%])\s*[-(]?\s*\d|\)\s*[-+*/]", words) or len(words) > 200:
        return None  # only a number, a date or something else
    value = _work_out(ast.parse(words.replace("* *", "**").strip(), mode="eval"))
    return _shown(value) if isinstance(value, (int, float)) and math.isfinite(value) else None


def _unit(name: str) -> tuple[str, str, float] | None:
    name = re.sub(r"^(?:degrees? |of )", "", name.strip().lower().replace("°", "")).strip()
    for spelled in (name, name.removesuffix("s"), re.sub(r"s? per ", " per ", name)):
        for kind, units in UNITS.items():
            if spelled in units:
                return kind, name, units[spelled]
    return None


def _convert(words: str) -> str | None:
    for pattern in CONVERT:
        if not (found := pattern.match(words)):
            continue
        said = found["amount"].lower().strip()
        amount = 0.5 if said.startswith("half") else float(said) if re.fullmatch(r"-?\d+(?:\.\d+)?", said) else _number(said)
        if amount is None:
            return None
        start, end = (re.sub(r"^degrees? ?", "", found[g].strip().lower().replace("°", "")).strip() for g in ("from", "to"))
        if start in HEAT and end in HEAT:
            a, b = HEAT[start], HEAT[end]
            celsius = {"f": (amount - 32) / 1.8, "c": amount, "k": amount - 273.15}[a]
            return f"{_shown(amount)} {CALLED[a]} is {_shown(round({'f': celsius * 1.8 + 32, 'c': celsius, 'k': celsius + 273.15}[b], 1))} {CALLED[b]}."
        one, other = _unit(start), _unit(end)
        if one and other and one[0] == other[0]:
            verb = "is" if amount == 1 else "are"
            return f"{_shown(amount)} {one[1]} {verb} {_shown(amount * one[2] / other[2])} {other[1]}."
    return None


def handle(command: str, said: str) -> Reply | None:
    said = _digits(said)
    try:
        if answer := _convert(said):
            return Reply(answer, chat=True)
        if found := WHAT_PERCENT.match(said):
            part, whole = float(found["a"] or found["c"]), float(found["b"] or found["d"])
            return Reply(f"{_shown(part / whole * 100)} percent.", chat=True)
        asked = ASKED.match(said)
        if asked and (answer := _sum(asked["sum"])):
            return Reply(f"That's {answer}.", chat=True)
    except ZeroDivisionError:
        return Reply("You can't divide by zero.", chat=True)
    except (ValueError, SyntaxError, OverflowError, KeyError):
        return None
    return None
