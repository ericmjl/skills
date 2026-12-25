# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""English pronunciation for TTS and conservative equivalence for ASR review."""

import re
from difflib import SequenceMatcher

SMALL = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen"
).split()
TENS = "zero ten twenty thirty forty fifty sixty seventy eighty ninety".split()
SCALES = "thousand million billion trillion quadrillion quintillion".split()
ORDINAL = dict(
    one="first",
    two="second",
    three="third",
    five="fifth",
    eight="eighth",
    nine="ninth",
    twelve="twelfth",
)


def cardinal(n):
    if n < 20:
        return SMALL[n]
    if n < 100:
        return TENS[n // 10] + ("-" + SMALL[n % 10] if n % 10 else "")
    for power in range(len(SCALES), -1, -1):
        factor = 1000**power if power else 100
        if n >= factor:
            head = cardinal(n // factor) + " " + (SCALES[power - 1] if power else "hundred")
            return head + (" " + cardinal(n % factor) if n % factor else "")


def ordinal(n):
    value = cardinal(n)
    last = value.split()[-1].split("-")[-1]
    ending = ORDINAL.get(last, last[:-1] + "ieth" if last.endswith("y") else last + "th")
    return value[: -len(last)] + ending


def pronounce(digits):
    whole, *fraction = digits.replace(",", "").split(".")
    if len(whole) > 18 or (len(whole) > 1 and whole.startswith("0")):
        result = " ".join(SMALL[int(c)] for c in whole)
    else:
        result = cardinal(int(whole or "0"))
    for part in fraction:
        result += " point " + " ".join(SMALL[int(x)] for x in part)
    return result


NUMBER = re.compile(
    r"(?P<sign>(?<![\w.])[+−-])?(?P<usd>\$)?"
    r"(?P<value>(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)*|"
    r"(?<![a-zA-Z])\.[0-9]+)(?P<suffix>st\b|nd\b|rd\b|th\b|[ \t]*%|[xX]\b|×)?",
    re.I,
)


def replace_number(match):
    sign, usd, value, suffix = match.groups()
    prefix = {"+": "plus ", "-": "minus ", "−": "minus "}.get(sign, "")
    text = pronounce(value)
    suffix = (suffix or "").strip().lower()
    if suffix in ("th", "st", "rd", "nd"):
        if "." in value:
            raise ValueError("Write the numerical reading explicitly")
        text = ordinal(int(value.replace(",", "")))
    elif suffix:
        text += " percent" if suffix == "%" else " times"
    if usd:
        text += " dollar" if value == "1" else " dollars"
    left = match.string[match.start() - 1 : match.start()]
    right = match.string[match.end() : match.end() + 1]
    return (" " if left.isalpha() else "") + prefix + text + (" " if right.isalpha() else "")


SUPERSCRIPTS = str.maketrans("⁺⁻⁰¹²³⁴⁵⁶⁷⁸⁹", "+-0123456789")


def spoken_text(text):
    text = re.sub(r"(?<=\d)([⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)", lambda m: "^" + m[1].translate(SUPERSCRIPTS), text)
    text = re.sub(r"(\d+(?:\.\d+)?)[eE]([+−-]?\d+)\b", r"\1 times ten to the power of \2", text)
    text = re.sub(r"(?<=\d)\s*[×xX]\s*(?=10\^)", " times ", text)
    text = re.sub(r"(?<=\d)\^([+−-]?\d+)\b", r" to the power of \1", text)
    for glyph, reading in (("¾", "three quarters"), ("½", "one half"), ("¼", "one quarter")):
        text = text.replace(glyph, " " + reading + " ")
    text = re.sub(
        r"(?<![\w/])(?:3/4|1/2|1/4)(?![\w/])",
        lambda m: {"3/4": "three quarters", "1/2": "one half", "1/4": "one quarter"}[m[0]],
        text,
    )
    text = re.sub(r"(?<=\d)\s*[×xX]\s*(?=\d)", " by ", text)
    text = re.sub(r"(?<=\d)\s*[–—-]\s*(?=\d)", " to ", text)
    text = re.sub(r"(?<=\d)/(?=\d)", " over ", text)
    text = NUMBER.sub(replace_number, text)
    if any(c.isnumeric() and not c.isalpha() for c in text):
        raise ValueError("Spell out unsupported numeric notation in spoken")
    return " ".join(text.split())


def tokens(text):
    # ASR and captions may use notation that requires manual pronunciation.
    # Keep the notation visible for review instead of aborting the entire batch.
    try:
        text = spoken_text(text)
    except ValueError:
        return re.findall(r"\w+|[^\w\s]", text.lower())
    text = text.replace("’", "'").lower().replace("-", " ")
    for pattern, expanded in (
        (r"\b(can't|cannot)\b", "can not"),
        (r"\bwon't\b", "will not"),
        (r"\bshan't\b", "shall not"),
        (r"n't\b", " not"),
        (r"'re\b", " are"),
        (r"'ve\b", " have"),
        (r"'ll\b", " will"),
        (r"'m\b", " am"),
        (r"\b(it|that|there|what|he|she|here)'s\b", r"\1 is"),
        (r"\bper cent\b", "percent"),
        (r"\bthree fourths\b", "three quarters"),
        (
            r"\b(hundred|thousand) and (?=(?:one|two|three|four|five|six|seven|eight|nine|ten|"
            r"eleven|twelve|\w+teen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)\b)",
            r"\1 ",
        ),
    ):
        text = re.sub(pattern, expanded, text)
    text = re.sub(r"\b(?:[a-z][. ]+)+[a-z]\b", lambda m: re.sub("[. ]", "", m[0]), text)
    # Align alternate readings of modern years without erasing numerical differences.
    text = re.sub(
        r"\b(nineteen|twenty) (?=(?:ten|eleven|twelve|thirteen|\w+teen|twenty|thirty|"
        r"forty|fifty|sixty|seventy|eighty|ninety)\b)",
        lambda m: "one thousand nine hundred " if m[1] == "nineteen" else "two thousand ",
        text,
    )
    return re.findall(r"[a-z0-9]+", text.replace("'", ""))


def numeric_content(text):
    numbers = set(SMALL + TENS + SCALES + ["hundred", "minus", "percent", "point", "half", "quarters"])
    return [token for token in tokens(text) if token in numbers or any(c.isnumeric() for c in token)]


def differences(expected, heard):
    a, b = tokens(expected), tokens(heard)
    diffs = []
    for tag, i, j, k, n in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag != "equal":
            diffs.append(dict(expected=" ".join(a[i:j]), heard=" ".join(b[k:n])))
    return diffs
