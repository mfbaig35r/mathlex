"""The prelude: every operation of the derivation language (``kernel/spec/prelude.md`` §3 to §9).

Each operation is an :class:`Operation` with a type rule and an evaluation.
Type rules run before any evaluation, so evaluation code may assume its
arguments have the types the rule accepted. Adding or changing an operation
is a kernel change with vectors.
"""

from __future__ import annotations

import datetime
import re
from decimal import Decimal
from typing import cast

from mathlex_kernel.core.values import (
    Applier,
    Checker,
    DeriveError,
    Operation,
    Opts,
    Value,
    iso_date,
    render,
)

ROUND_HALF_EVEN, ROUND_HALF_UP = "ROUND_HALF_EVEN", "ROUND_HALF_UP"
MODES = {"half_even": ROUND_HALF_EVEN, "half_up": ROUND_HALF_UP}
WHITESPACE = " \t\n\r"
#: The closed case-mapped range: ASCII letters and the Latin-1 letters with a 1:1 mapping.
LOWER_TO_UPPER = {chr(c): chr(c - 32) for c in range(0x61, 0x7B)} | {
    chr(c): chr(c - 32) for c in range(0xE0, 0xFF) if c != 0xF7
}
UPPER_TO_LOWER = {upper: lower for lower, upper in LOWER_TO_UPPER.items()}
LETTERS = frozenset(LOWER_TO_UPPER) | frozenset(UPPER_TO_LOWER) | {"\u00df", "\u00ff"}
DIGITS = frozenset("0123456789")

UNITS = [
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
]
TENS = [
    "zero",
    "ten",
    "twenty",
    "thirty",
    "forty",
    "fifty",
    "sixty",
    "seventy",
    "eighty",
    "ninety",
]
SCALES = ("", "thousand", "million", "billion", "trillion", "quadrillion")
ORDINAL_WORDS = {
    "one": "first",
    "two": "second",
    "three": "third",
    "five": "fifth",
    "eight": "eighth",
    "nine": "ninth",
    "twelve": "twelfth",
}
MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]
NUMBER_TEXT = re.compile(r"^\(?-?[$\u20ac\u00a3]?[0-9][0-9,]*(\.[0-9]+)?\)?$")
DATE_PATTERNS = {
    "iso": re.compile(r"^(?P<y>[0-9]{4})-(?P<m>[0-9]{2})-(?P<d>[0-9]{2})$"),
    "us": re.compile(r"^(?P<m>[0-9]{1,2})/(?P<d>[0-9]{1,2})/(?P<y>[0-9]{4})$"),
    "long": re.compile(r"^(?P<month>[A-Za-z]+) (?P<d>[0-9]{1,2}), (?P<y>[0-9]{4})$"),
    "day_month_long": re.compile(
        r"^(?P<d>[0-9]{1,2}) (?P<month>[A-Za-z]+) (?P<y>[0-9]{4})$"
    ),
}
FORMATS = ("iso", "us", "us_padded", "long", "day_month_long", "legal")
WEEKDAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
MAX_BUSINESS_DAYS = 36500


# --------------------------------------------------------------------------
# Type-rule helpers
# --------------------------------------------------------------------------


def _expect(types: list[str], wanted: str, path: str) -> None:
    for index, found in enumerate(types):
        if found != wanted:
            raise DeriveError(
                "type", f"argument {index} is {found}, not {wanted}", path
            )


def _item(list_type: str, path: str) -> str:
    if not list_type.startswith("list:"):
        raise DeriveError("type", f"argument 0 is {list_type}, not a list", path)
    return list_type.removeprefix("list:")


def _all(wanted: str, result: str) -> Checker:
    """Every argument is ``wanted``; the result is ``result``."""

    def checker(types: list[str], _: Opts, path: str) -> str:
        _expect(types, wanted, path)
        return result

    return checker


def _signature(wanted: tuple[str, ...], result: str) -> Checker:
    """Arguments match ``wanted`` position by position; the result is ``result``."""

    def checker(types: list[str], _: Opts, path: str) -> str:
        for index, (found, want) in enumerate(zip(types, wanted, strict=True)):
            if found != want:
                raise DeriveError(
                    "type", f"argument {index} is {found}, not {want}", path
                )
        return result

    return checker


def _list_of(item: str | None, result: str) -> Checker:
    """One argument, a list (of ``item`` when given); the result is ``result``."""

    def checker(types: list[str], _: Opts, path: str) -> str:
        if item is not None and _item(types[0], path) not in (item, "any"):
            raise DeriveError("type", f"a list of {item}s is needed", path)
        _item(types[0], path)
        return result

    return checker


def _number_or_text(types: list[str], _: Opts, path: str) -> None:
    if types[0] not in ("number", "text"):
        raise DeriveError("type", f"argument 0 is {types[0]}, not number or text", path)


def _numbers_or_list(types: list[str], opts: Opts, path: str) -> str:
    if len(types) == 1 and types[0].startswith("list:"):
        return _list_of("number", "number")(types, opts, path)
    return _all("number", "number")(types, opts, path)


def _min_max(types: list[str], _: Opts, path: str) -> str:
    """Numbers or dates, single or in lists, all of one type (ADR 0018)."""
    kinds = {t.removeprefix("list:") for t in types} - {"any"}
    if len(kinds) > 1 or not kinds <= {"number", "date"}:
        found = ", ".join(types)
        raise DeriveError("type", f"arguments are {found}, not numbers or dates", path)
    return kinds.pop() if kinds else "number"


def _mode(opts: Opts, path: str) -> str:
    mode = opts.get("mode", "half_even")
    if not isinstance(mode, str) or mode not in MODES:
        raise DeriveError(
            "option", f"mode must be half_even or half_up, not {mode!r}", path
        )
    return MODES[str(mode)]


def _int_option(
    opts: Opts,
    name: str,
    path: str,
    *,
    minimum: int | None = None,
    default: int | None = None,
) -> int:
    value = opts.get(name, default)
    if (
        not isinstance(value, int)
        or isinstance(value, bool)
        or (minimum is not None and value < minimum)
    ):
        bound = "" if minimum is None else f" >= {minimum}"
        raise DeriveError("option", f"{name} must be an integer{bound}", path)
    return value


def _text_option(
    opts: Opts, name: str, path: str, default: str | None = None
) -> str | None:
    value = opts.get(name, default)
    if value is not None and not isinstance(value, str):
        raise DeriveError("option", f"{name} must be text", path)
    return value


def _bool_option(opts: Opts, name: str, path: str, default: bool) -> bool:
    value = opts.get(name, default)
    if not isinstance(value, bool):
        raise DeriveError("option", f"{name} must be true or false", path)
    return value


def _choice_option(
    opts: Opts, name: str, path: str, choices: tuple[str, ...], default: str
) -> str:
    value = opts.get(name, default)
    if value not in choices:
        raise DeriveError(
            "option", f"{name} must be one of {list(choices)}, not {value!r}", path
        )
    return str(value)


def _texts_option(opts: Opts, name: str, path: str, *, required: bool) -> list[str]:
    value = opts.get(name, [])
    if (
        not isinstance(value, list)
        or not all(isinstance(item, str) for item in value)
        or (required and not value)
    ):
        raise DeriveError("option", f"{name} must be a non-empty list of texts", path)
    return [str(item) for item in value]


def _rounded(place_option: str, minimum: int | None) -> Checker:
    def checker(types: list[str], opts: Opts, path: str) -> str:
        _expect(types, "number", path)
        _int_option(opts, place_option, path, minimum=minimum)
        _mode(opts, path)
        return "number"

    return checker


def _check_same(types: list[str], _: Opts, path: str) -> str:
    if types[0] != types[1]:
        raise DeriveError("type", f"cannot compare {types[0]} with {types[1]}", path)
    return "bool"


def _check_ordered(types: list[str], _: Opts, path: str) -> str:
    if types[0] != types[1] or types[0] not in ("number", "date"):
        raise DeriveError("type", f"cannot order {types[0]} and {types[1]}", path)
    return "bool"


def _check_if(types: list[str], _: Opts, path: str) -> str:
    _expect(types[:1], "bool", path)
    if types[1] != types[2]:
        raise DeriveError("type", f"branches are {types[1]} and {types[2]}", path)
    return types[1]


def _check_join(types: list[str], opts: Opts, path: str) -> str:
    _list_of("text", "text")(types, opts, path)
    if "sep" not in opts:
        raise DeriveError("option", "sep is required", path)
    _text_option(opts, "sep", path)
    _text_option(opts, "final", path)
    return "text"


def _check_format(types: list[str], opts: Opts, path: str) -> str:
    pattern, names = opts.get("pattern"), opts.get("names", [])
    if not isinstance(pattern, str):
        raise DeriveError("option", "pattern must be text", path)
    if (
        not isinstance(names, list)
        or len(names) != len(types)
        or not all(isinstance(n, str) for n in names)
    ):
        raise DeriveError("option", "names must list one name per argument", path)
    for index, found in enumerate(types):
        if found.startswith("list:"):
            raise DeriveError("type", f"argument {index} is a list", path)
    holes = set(re.findall(r"\{([^{}]*)\}", pattern))
    if holes != set(names):
        raise DeriveError(
            "option", f"pattern holes {sorted(holes)} do not match names {names}", path
        )
    return "text"


def _check_money(types: list[str], opts: Opts, path: str) -> str:
    _number_or_text(types, opts, path)
    _text_option(opts, "symbol", path, "$")
    _bool_option(opts, "cents", path, True)
    return "text"


def _check_money_words(types: list[str], opts: Opts, path: str) -> str:
    _number_or_text(types, opts, path)
    _text_option(opts, "unit", path, "Dollars")
    return "text"


def _check_percent(types: list[str], opts: Opts, path: str) -> str:
    _number_or_text(types, opts, path)
    _int_option(opts, "places", path, minimum=0, default=2)
    _mode(opts, path)
    return "text"


def _check_number_or_text(result: str) -> Checker:
    def checker(types: list[str], opts: Opts, path: str) -> str:
        _number_or_text(types, opts, path)
        return result

    return checker


def _check_ordinal(types: list[str], opts: Opts, path: str) -> str:
    _number_or_text(types, opts, path)
    _bool_option(opts, "words", path, False)
    return "text"


def _check_parse_date(types: list[str], opts: Opts, path: str) -> str:
    _expect(types, "text", path)
    _choice_option(opts, "pattern", path, tuple(DATE_PATTERNS), "iso")
    return "date"


def _check_date_format(types: list[str], opts: Opts, path: str) -> str:
    _expect(types, "date", path)
    _choice_option(opts, "pattern", path, FORMATS, "iso")
    return "text"


def _check_add_months(types: list[str], opts: Opts, path: str) -> str:
    _signature(("date", "number"), "date")(types, opts, path)
    _choice_option(opts, "end_of_month", path, ("clamp", "preserve"), "clamp")
    return "date"


def _check_business_days(types: list[str], opts: Opts, path: str) -> str:
    _signature(("date", "number"), "date")(types, opts, path)
    for holiday in _texts_option(opts, "calendar", path, required=False):
        iso_date(holiday, path, "option")
    for day in _texts_option(opts, "weekend", path, required=False) or ["sat", "sun"]:
        if day not in WEEKDAYS:
            raise DeriveError("option", f"weekend day {day!r} is not mon..sun", path)
    return "date"


def _check_day_count(types: list[str], opts: Opts, path: str) -> str:
    _signature(("date", "date"), "number")(types, opts, path)
    _choice_option(opts, "convention", path, ("actual", "30/360"), "actual")
    return "number"


def _check_option(types: list[str], opts: Opts, path: str) -> str:
    _expect(types, "text", path)
    _texts_option(opts, "choices", path, required=True)
    return "text"


def _check_yes_no(types: list[str], opts: Opts, path: str) -> str:
    _expect(types, "bool", path)
    _text_option(opts, "yes", path, "Yes")
    _text_option(opts, "no", path, "No")
    return "text"


# --------------------------------------------------------------------------
# Evaluation helpers
# --------------------------------------------------------------------------


def _numbers(values: list[Value]) -> list[Decimal]:
    source = values[0] if len(values) == 1 and isinstance(values[0], list) else values
    return [v for v in source if isinstance(v, Decimal)]


def _texts(values: list[Value]) -> list[str]:
    source = values[0] if len(values) == 1 and isinstance(values[0], list) else values
    return [v for v in source if isinstance(v, str)]


def _quantize(value: Decimal, places: int, mode: str) -> Decimal:
    return value.quantize(Decimal(1).scaleb(-places), rounding=mode)


def _parse_number(value: Value, path: str) -> Decimal:
    """A number as given, or text with grouping commas, a currency sign or parentheses."""
    if isinstance(value, Decimal):
        return value
    text = str(value).strip(WHITESPACE)
    if not NUMBER_TEXT.match(text):
        raise DeriveError("parse", f"{text!r} is not a number", path)
    negative = text.startswith("(") or "-" in text
    digits = re.sub(r"[^0-9.]", "", text)
    return -Decimal(digits) if negative else Decimal(digits)


def _integral(value: Decimal, path: str) -> int:
    if value != value.to_integral_value():
        raise DeriveError("domain", f"{format(value, 'f')} is not a whole number", path)
    return int(value)


def _integer_words(number: int, path: str) -> str:
    if number < 0 or number >= 10**18:
        raise DeriveError("domain", f"{number} is outside the range of words", path)
    if number == 0:
        return "zero"
    parts: list[str] = []
    for scale in reversed(range(len(SCALES))):
        chunk, number = divmod(number, 1000**scale)
        if chunk:
            parts.append(f"{_chunk_words(chunk)} {SCALES[scale]}".strip())
    return " ".join(parts)


def _chunk_words(chunk: int) -> str:
    hundreds, rest = divmod(chunk, 100)
    words = [f"{UNITS[hundreds]} hundred"] if hundreds else []
    if rest >= 20:
        tens, ones = divmod(rest, 10)
        words.append(TENS[tens] + (f"-{UNITS[ones]}" if ones else ""))
    elif rest:
        words.append(UNITS[rest])
    return " ".join(words)


def _ordinal_words(number: int, path: str) -> str:
    words = _integer_words(number, path)
    head, sep, last = (
        words.rpartition("-")
        if "-" in words.rsplit(" ", 1)[-1]
        else words.rpartition(" ")
    )
    if last in ORDINAL_WORDS:
        return head + sep + ORDINAL_WORDS[last]
    if last.endswith("y"):
        return head + sep + last[:-1] + "ieth"
    return head + sep + last + "th"


def _ordinal_suffix(number: int) -> str:
    if number % 100 in (11, 12, 13):
        return "th"
    return {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")


def _group(value: Decimal, places: int) -> str:
    return f"{value:,.{places}f}"


def _title_words(text: str) -> str:
    return re.sub(r"(^|[ -])([a-z])", lambda m: m.group(1) + m.group(2).upper(), text)


def _month(name: str, path: str) -> int:
    lowered = name.lower()
    for index, month in enumerate(MONTHS, start=1):
        if month.lower() == lowered:
            return index
    raise DeriveError("parse", f"{name!r} is not a month", path)


def _make_date(year: int, month: int, day: int, path: str) -> datetime.date:
    try:
        return datetime.date(year, month, day)
    except ValueError as error:
        raise DeriveError(
            "parse", f"{year}-{month}-{day} is not a calendar date", path
        ) from error


def _last_day(year: int, month: int) -> int:
    following = datetime.date(year + (month == 12), month % 12 + 1, 1)
    return (following - datetime.timedelta(days=1)).day


# --------------------------------------------------------------------------
# Appliers
# --------------------------------------------------------------------------


def _product(values: list[Value], _: Opts, __: str) -> Value:
    result = Decimal(1)
    for number in _numbers(values):
        result *= number
    return result


def _div(values: list[Value], opts: Opts, path: str) -> Value:
    left, right = _numbers(values)
    return _quantize(
        left / right, _int_option(opts, "scale", path, minimum=0), _mode(opts, path)
    )


def _round(values: list[Value], opts: Opts, path: str) -> Value:
    return _quantize(
        _numbers(values)[0], _int_option(opts, "place", path), _mode(opts, path)
    )


def _extreme(values: list[Value], path: str, *, largest: bool) -> Value:
    items = [x for v in values for x in (v if isinstance(v, list) else [v])]
    if not items:
        raise DeriveError("empty", f"{'max' if largest else 'min'} of nothing", path)
    return max(items) if largest else min(items)


def _eq(left: Value, right: Value) -> bool:
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(
            _eq(a, b) for a, b in zip(left, right, strict=True)
        )
    return left == right


def _ordered(left: Value, right: Value, *, strict: bool) -> bool:
    if isinstance(left, Decimal) and isinstance(right, Decimal):
        return left < right if strict else left <= right
    if isinstance(left, datetime.date) and isinstance(right, datetime.date):
        return left < right if strict else left <= right
    raise DeriveError("type", "only numbers and dates are ordered")


def _all_equal(values: list[Value], _: Opts, __: str) -> Value:
    items = cast(list[Value], values[0])
    return all(_eq(items[0], item) for item in items[1:])


def _map_case(table: dict[str, str]) -> Applier:
    def apply(values: list[Value], _: Opts, path: str) -> Value:
        text = str(values[0])
        for char in text:
            if ord(char) > 0xFF:
                raise DeriveError(
                    "text_range",
                    f"U+{ord(char):04X} is outside the case-mapped range",
                    path,
                )
        return "".join(table.get(char, char) for char in text)

    return apply


def _title(values: list[Value], opts: Opts, path: str) -> Value:
    lowered = str(_map_case(UPPER_TO_LOWER)(values, opts, path))
    out, start = [], True
    for char in lowered:
        out.append(
            LOWER_TO_UPPER.get(char, char) if start and char in LETTERS else char
        )
        start = char not in LETTERS and char not in DIGITS
    return "".join(out)


def _join(values: list[Value], opts: Opts, _: str) -> Value:
    texts = _texts(values)
    sep, final = str(opts["sep"]), opts.get("final")
    if final is None or len(texts) < 2:
        return sep.join(texts)
    return sep.join(texts[:-1]) + str(final) + texts[-1]


def _format(values: list[Value], opts: Opts, path: str) -> Value:
    text = str(opts["pattern"])
    for name, value in zip(cast(list[str], opts["names"]), values, strict=True):
        text = text.replace("{" + name + "}", render(value, path))
    return text


def _money(values: list[Value], opts: Opts, path: str) -> Value:
    amount = _parse_number(values[0], path)
    places = 2 if _bool_option(opts, "cents", path, True) else 0
    rounded = _quantize(amount, places, ROUND_HALF_EVEN)
    sign = "-" if rounded < 0 else ""
    return (
        f"{sign}{_text_option(opts, 'symbol', path, '$')}{_group(abs(rounded), places)}"
    )


def _money_words(values: list[Value], opts: Opts, path: str) -> Value:
    amount = _quantize(_parse_number(values[0], path), 2, ROUND_HALF_EVEN)
    if amount < 0:
        raise DeriveError("domain", "money words need a non-negative amount", path)
    whole, cents = divmod(int(amount * 100), 100)
    unit = _text_option(opts, "unit", path, "Dollars")
    return f"{_title_words(_integer_words(whole, path))} {unit} and {cents:02d}/100"


def _integer_words_op(values: list[Value], _: Opts, path: str) -> Value:
    return _integer_words(_integral(_parse_number(values[0], path), path), path)


def _ordinal(values: list[Value], opts: Opts, path: str) -> Value:
    number = _integral(_parse_number(values[0], path), path)
    if number < 1:
        raise DeriveError("domain", f"{number} has no ordinal", path)
    if _bool_option(opts, "words", path, False):
        return _ordinal_words(number, path)
    return f"{number}{_ordinal_suffix(number)}"


def _percent(values: list[Value], opts: Opts, path: str) -> Value:
    places = _int_option(opts, "places", path, minimum=0, default=2)
    rate = _quantize(_parse_number(values[0], path) * 100, places, _mode(opts, path))
    return f"{format(rate, 'f')}%"


def _check_number(types: list[str], opts: Opts, path: str) -> str:
    _number_or_text(types, opts, path)
    _bool_option(opts, "percent", path, False)
    return "number"


def _number(values: list[Value], opts: Opts, path: str) -> Value:
    """The number a text denotes, decimals kept; with ``percent``, a text ending in
    ``%`` as the fraction it denotes. A number is returned as it is."""
    value = values[0]
    if not _bool_option(opts, "percent", path, False) or isinstance(value, Decimal):
        return _parse_number(value, path)
    text = str(value).strip(WHITESPACE)
    if not text.endswith("%"):
        raise DeriveError("parse", f"{text!r} is not a percentage", path)
    return _parse_number(text[:-1], path) / 100


def _integer(values: list[Value], _: Opts, path: str) -> Value:
    return Decimal(_integral(_parse_number(values[0], path), path))


def _parse_date(values: list[Value], opts: Opts, path: str) -> Value:
    pattern = _choice_option(opts, "pattern", path, tuple(DATE_PATTERNS), "iso")
    match = DATE_PATTERNS[pattern].match(str(values[0]).strip(WHITESPACE))
    if match is None:
        raise DeriveError("parse", f"{values[0]!r} is not a {pattern} date", path)
    parts = match.groupdict()
    month = _month(parts["month"], path) if "month" in parts else int(parts["m"])
    return _make_date(int(parts["y"]), month, int(parts["d"]), path)


def _date_format(values: list[Value], opts: Opts, path: str) -> Value:
    date = cast(datetime.date, values[0])
    pattern = _choice_option(opts, "pattern", path, FORMATS, "iso")
    month = MONTHS[date.month - 1]
    if pattern == "iso":
        return date.isoformat()
    if pattern == "us":
        return f"{date.month}/{date.day}/{date.year}"
    if pattern == "us_padded":
        return f"{date.month:02d}/{date.day:02d}/{date.year}"
    if pattern == "long":
        return f"{month} {date.day}, {date.year}"
    if pattern == "day_month_long":
        return f"{date.day} {month} {date.year}"
    return f"the {date.day}{_ordinal_suffix(date.day)} day of {month}, {date.year}"


def _add_days(values: list[Value], _: Opts, path: str) -> Value:
    date, days = (
        cast(datetime.date, values[0]),
        _integral(cast(Decimal, values[1]), path),
    )
    return date + datetime.timedelta(days=days)


def _add_months(values: list[Value], opts: Opts, path: str) -> Value:
    date, months = (
        cast(datetime.date, values[0]),
        _integral(cast(Decimal, values[1]), path),
    )
    index = date.year * 12 + (date.month - 1) + months
    year, month = divmod(index, 12)
    last = _last_day(year, month + 1)
    preserve = (
        _choice_option(opts, "end_of_month", path, ("clamp", "preserve"), "clamp")
        == "preserve"
    )
    at_end = preserve and date.day == _last_day(date.year, date.month)
    return datetime.date(year, month + 1, last if at_end else min(date.day, last))


def _add_business_days(values: list[Value], opts: Opts, path: str) -> Value:
    date, count = (
        cast(datetime.date, values[0]),
        _integral(cast(Decimal, values[1]), path),
    )
    if abs(count) > MAX_BUSINESS_DAYS:
        raise DeriveError(
            "domain", f"{count} business days is more than {MAX_BUSINESS_DAYS}", path
        )
    holidays = {
        iso_date(h, path, "option")
        for h in _texts_option(opts, "calendar", path, required=False)
    }
    weekend = {
        WEEKDAYS[d]
        for d in _texts_option(opts, "weekend", path, required=False) or ["sat", "sun"]
    }
    step = datetime.timedelta(days=1 if count >= 0 else -1)
    remaining = abs(count)
    while remaining:
        date += step
        if date.weekday() not in weekend and date not in holidays:
            remaining -= 1
    return date


def _day_count(values: list[Value], opts: Opts, path: str) -> Value:
    start, end = cast(datetime.date, values[0]), cast(datetime.date, values[1])
    if (
        _choice_option(opts, "convention", path, ("actual", "30/360"), "actual")
        == "actual"
    ):
        return Decimal((end - start).days)
    d1, d2 = min(start.day, 30), end.day
    if d1 == 30:
        d2 = min(d2, 30)
    return Decimal(
        360 * (end.year - start.year) + 30 * (end.month - start.month) + (d2 - d1)
    )


def _option(values: list[Value], opts: Opts, path: str) -> Value:
    choices = _texts_option(opts, "choices", path, required=True)
    if values[0] not in choices:
        raise DeriveError("domain", f"{values[0]!r} is not one of {choices}", path)
    return values[0]


def _yes_no(values: list[Value], opts: Opts, path: str) -> Value:
    chosen = "yes" if values[0] is True else "no"
    return str(_text_option(opts, chosen, path, "Yes" if chosen == "yes" else "No"))


OPERATIONS: dict[str, Operation] = {
    # Arithmetic
    "core.add": Operation(
        (2, None),
        _all("number", "number"),
        lambda v, o, p: sum(_numbers(v), Decimal(0)),
    ),
    "core.sub": Operation(
        (2, 2),
        _all("number", "number"),
        lambda v, o, p: _numbers(v)[0] - _numbers(v)[1],
    ),
    "core.mul": Operation((2, None), _all("number", "number"), _product),
    "core.div": Operation((2, 2), _rounded("scale", 0), _div),
    "core.round": Operation((1, 1), _rounded("place", None), _round),
    "core.min": Operation(
        (1, None), _min_max, lambda v, o, p: _extreme(v, p, largest=False)
    ),
    "core.max": Operation(
        (1, None), _min_max, lambda v, o, p: _extreme(v, p, largest=True)
    ),
    "core.sum": Operation(
        (1, None), _numbers_or_list, lambda v, o, p: sum(_numbers(v), Decimal(0))
    ),
    # Logic
    "core.eq": Operation((2, 2), _check_same, lambda v, o, p: _eq(v[0], v[1])),
    "core.lt": Operation(
        (2, 2), _check_ordered, lambda v, o, p: _ordered(v[0], v[1], strict=True)
    ),
    "core.le": Operation(
        (2, 2), _check_ordered, lambda v, o, p: _ordered(v[0], v[1], strict=False)
    ),
    "core.and": Operation(
        (2, None), _all("bool", "bool"), lambda v, o, p: all(x is True for x in v)
    ),
    "core.or": Operation(
        (2, None), _all("bool", "bool"), lambda v, o, p: any(x is True for x in v)
    ),
    "core.not": Operation(
        (1, 1), _all("bool", "bool"), lambda v, o, p: v[0] is not True
    ),
    "core.if": Operation(
        (3, 3), _check_if, lambda v, o, p: v[1] if v[0] is True else v[2]
    ),
    "core.all_equal": Operation((1, 1), _list_of(None, "bool"), _all_equal),
    "core.count": Operation(
        (1, 1),
        _list_of(None, "number"),
        lambda v, o, p: Decimal(len(cast(list[Value], v[0]))),
    ),
    # Text
    "core.upper": Operation((1, 1), _all("text", "text"), _map_case(LOWER_TO_UPPER)),
    "core.lower": Operation((1, 1), _all("text", "text"), _map_case(UPPER_TO_LOWER)),
    "core.title": Operation((1, 1), _all("text", "text"), _title),
    "core.trim": Operation(
        (1, 1), _all("text", "text"), lambda v, o, p: str(v[0]).strip(WHITESPACE)
    ),
    "core.concat": Operation(
        (1, None), _all("text", "text"), lambda v, o, p: "".join(_texts(v))
    ),
    "core.join": Operation((1, 1), _check_join, _join),
    "core.lines": Operation(
        (1, 1), _list_of("text", "text"), lambda v, o, p: "\n".join(_texts(v))
    ),
    "core.format": Operation((0, None), _check_format, _format),
    # Money and numbers
    "core.money": Operation((1, 1), _check_money, _money),
    "core.money_words": Operation((1, 1), _check_money_words, _money_words),
    "core.integer_words": Operation(
        (1, 1), _check_number_or_text("text"), _integer_words_op
    ),
    "core.ordinal": Operation((1, 1), _check_ordinal, _ordinal),
    "core.percent": Operation((1, 1), _check_percent, _percent),
    "core.integer": Operation((1, 1), _check_number_or_text("number"), _integer),
    "core.number": Operation((1, 1), _check_number, _number),
    # Dates
    "core.parse_date": Operation((1, 1), _check_parse_date, _parse_date),
    "core.date_format": Operation((1, 1), _check_date_format, _date_format),
    "core.add_days": Operation(
        (2, 2), _signature(("date", "number"), "date"), _add_days
    ),
    "core.add_months": Operation((2, 2), _check_add_months, _add_months),
    "core.add_business_days": Operation(
        (2, 2), _check_business_days, _add_business_days
    ),
    "core.day_count": Operation((2, 2), _check_day_count, _day_count),
    # Choices
    "core.option": Operation((1, 1), _check_option, _option),
    "core.yes_no": Operation((1, 1), _check_yes_no, _yes_no),
    "core.present": Operation(
        (1, 1), _all("text", "bool"), lambda v, o, p: str(v[0]).strip(WHITESPACE) != ""
    ),
    "core.absent": Operation(
        (1, 1), _all("text", "bool"), lambda v, o, p: str(v[0]).strip(WHITESPACE) == ""
    ),
}
