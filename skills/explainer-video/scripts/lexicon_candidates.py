"""Find spoken terms that still need an ear, and rank respelling candidates.

No TTS model is imported here. Callers pass a synthesizer and a scorer.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from check_script import (
    TOKEN_RE,
    _looks_like_jargon,  # shared with check_script
)
from normalize import (
    Entry,
    Lexicon,
    LexiconError,
    _pattern,
    is_confirmed,
    validate_cmu,
)
from pronunciation_qa import (
    Transcript,
    ipa_phones,
    phones_match,
    score_alignment,
    select_span,
)
from timeline import Script

FUNCTION_WORDS = frozenset(
    [
        "a",
        "an",
        "the",
        "and",
        "or",
        "but",
        "so",
        "you",
        "your",
        "we",
        "they",
        "it",
        "this",
        "that",
        "those",
        "then",
        "now",
        "finally",
        "to",
        "of",
        "in",
        "on",
        "for",
        "with",
        "as",
        "is",
        "are",
        "was",
        "be",
        "if",
        "every",
        "its",
        "own",
    ]
)

HOMOGRAPHS: dict[str, str] = {
    "live": "liv as in give, or lyve as in hive",
    "kernel": "kernel; the trap is colonel",
    "lead": "leed the metal, or led the verb",
    "read": "reed the verb, or red the past tense",
    "bass": "base the fish, or bass the low note",
    "bow": "boh the ribbon, or bow the bend",
    "tear": "teer the rip, or tare the drop",
    "wind": "the breeze, or wynd the crank",
    "close": "cloze the verb, or clohs the adjective",
    "row": "roh the line, or the fight",
    "content": "CON-tent the noun, or con-TENT the adjective",
    "attribute": "AT-tribute the noun, or at-TRI-bute the verb",
    "project": "PROJ-ect the noun, or pro-JECT the verb",
    "record": "REC-ord the noun, or re-CORD the verb",
    "present": "PREZ-ent the noun, or pre-ZENT the verb",
}

MISHEARS: dict[str, str] = {
    "kernel": "colonel",
    "live": "lyve",
}

LETTER_NAMES: dict[str, str] = {
    "a": "ay",
    "b": "bee",
    "c": "see",
    "d": "dee",
    "e": "ee",
    "f": "eff",
    "g": "jee",
    "h": "aitch",
    "i": "eye",
    "j": "jay",
    "k": "kay",
    "l": "el",
    "m": "em",
    "n": "en",
    "o": "oh",
    "p": "pee",
    "q": "cue",
    "r": "ar",
    "s": "ess",
    "t": "tee",
    "u": "you",
    "v": "vee",
    "w": "double you",
    "x": "eks",
    "y": "why",
    "z": "zee",
}

PHONE_CHUNKS: dict[str, str] = {
    "m": "m",
    "n": "n",
    "ŋ": "ng",
    "p": "p",
    "b": "b",
    "t": "t",
    "d": "d",
    "k": "k",
    "ɡ": "g",
    "g": "g",
    "f": "f",
    "v": "v",
    "s": "s",
    "z": "z",
    "θ": "th",
    "ð": "dh",
    "ʃ": "sh",
    "ʒ": "zh",
    "tʃ": "ch",
    "dʒ": "j",
    "h": "h",
    "l": "l",
    "r": "r",
    "w": "w",
    "j": "y",
    "i": "ee",
    "ɪ": "ih",
    "e": "eh",
    "ɛ": "eh",
    "æ": "a",
    "ɑ": "ah",
    "ɔ": "aw",
    "o": "oh",
    "oʊ": "oh",
    "ʊ": "uu",
    "u": "oo",
    "ʌ": "uh",
    "ə": "uh",
    "ɚ": "er",
    "ɜ": "er",
    "aɪ": "eye",
    "eɪ": "ay",
    "ɔɪ": "oy",
    "aʊ": "ow",
}

VOWEL_CHUNKS = frozenset(
    {
        "ee",
        "ih",
        "eh",
        "a",
        "ah",
        "aw",
        "oh",
        "uu",
        "oo",
        "uh",
        "er",
        "eye",
        "ay",
        "oy",
        "ow",
    }
)


@dataclass(frozen=True)
class ReviewTerm:
    """One word or phrase the review page should play.

    :param term: Written form from the script or the lexicon.
    :param reason: Why the scan kept it.
    :param context: The first spoken line that contains it.
    :param beat_index: Beat number of that line.
    """

    term: str
    reason: str
    context: str
    beat_index: int


@dataclass(frozen=True)
class Candidate:
    """One respelling the voice can try.

    :param respelling: Plain words sent to TTS for this take.
    :param source: Which rule produced it.
    """

    respelling: str
    source: str


@dataclass(frozen=True)
class TakeScore:
    """Scores for one isolated or carrier clip.

    :param kind: ``isolated`` or ``carrier``.
    :param text: Spoken text sent to TTS.
    :param wav: Relative posix path from the review directory.
    :param whisper_ratio: Whole-line Whisper agreement.
    :param phoneme_ok: Phoneme match, or None when decoding was skipped.
    :param transcript: Whisper text.
    """

    kind: str
    text: str
    wav: str
    whisper_ratio: float
    phoneme_ok: bool | None
    transcript: str


@dataclass(frozen=True)
class ScoredCandidate:
    """A respelling with ranked takes.

    :param respelling: Plain words Eric heard.
    :param source: Which rule produced it.
    :param rank: 1-based order after scoring. Mishears sort last.
    :param takes: Isolated and carrier clips.
    """

    respelling: str
    source: str
    rank: int
    takes: tuple[TakeScore, ...]


@dataclass(frozen=True)
class TermReview:
    """One term on the review page, with scored candidates.

    :param term: Written form.
    :param reason: Why the scan kept it.
    :param context: The first spoken line that contains it.
    :param beat_index: Beat number of that line.
    :param reference_ipa: espeak IPA of the written term.
    :param voice_id: Voice that spoke the takes.
    :param candidates: Ranked respellings.
    """

    term: str
    reason: str
    context: str
    beat_index: int
    reference_ipa: str
    voice_id: str
    candidates: tuple[ScoredCandidate, ...]


def load_common_words(path: Path) -> frozenset[str]:
    """Load the frequency filter.

    :param path: Text file, one word per line. ``#`` comments are skipped.
    :returns: Lowercase words.
    """
    words: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip().lower()
        if not stripped or stripped.startswith("#"):
            continue
        words.append(stripped.split()[0])
    return frozenset(words)


def scan_terms(
    script: Script,
    lexicon: Lexicon,
    common: frozenset[str],
    also: tuple[str, ...] = (),
) -> tuple[ReviewTerm, ...]:
    """Return spoken terms that do not have a confirmed reading.

    :param script: Parsed explainer script.
    :param lexicon: Skill lexicon.
    :param common: Lowercase words that look ordinary.
    :param also: Extra spellings to queue when they occur.
    :returns: Terms in first-seen order.
    """
    found: list[ReviewTerm] = []
    seen: set[str] = set()

    def add(term: str, reason: str, context: str, beat_index: int) -> None:
        key = term.casefold()
        if key in seen:
            return
        existing = lexicon.get(term)
        if existing is not None and is_confirmed(existing):
            return
        seen.add(key)
        found.append(
            ReviewTerm(
                term=term,
                reason=reason,
                context=context,
                beat_index=beat_index,
            )
        )

    extras = {item.casefold() for item in also}
    for beat in script.beats:
        covered: list[tuple[int, int]] = []
        for start, end, entry in lexicon.hits(beat.spoken):
            covered.append((start, end))
            if not is_confirmed(entry):
                add(entry.term, "unconfirmed-entry", beat.spoken, beat.index)
        for match in TOKEN_RE.finditer(beat.spoken):
            raw = match.group(1) if match.group(1) is not None else match.group(0)
            token = raw.strip()
            if not token:
                continue
            span = match.span()
            if any(start <= span[0] and span[1] <= end for start, end in covered):
                continue
            reason = _token_reason(token, common, extras)
            if reason is None:
                continue
            add(token, reason, beat.spoken, beat.index)
        # TOKEN_RE does not match a word that sits against a period, so
        # ``--also tests`` still has to see "tests." in a spoken line.
        for match in re.finditer(r"[A-Za-z]+", beat.spoken):
            token = match.group(0)
            if token.casefold() not in extras:
                continue
            span = match.span()
            if any(start <= span[0] and span[1] <= end for start, end in covered):
                continue
            add(token, "also", beat.spoken, beat.index)
    return tuple(found)


def _token_reason(token: str, common: frozenset[str], extras: set[str]) -> str | None:
    """Classify one token, or return None when the review can ignore it.

    :param token: Surface form from the spoken line.
    :param common: Frequency filter.
    :param extras: Casefolded ``--also`` spellings.
    :returns: A reason string, or None.
    """
    folded = token.casefold()
    if folded in extras:
        return "also"
    if _looks_like_jargon(token):
        return "jargon"
    if folded in HOMOGRAPHS:
        return "homograph"
    if "-" in token:
        return "hyphenated"
    letters = "".join(ch for ch in folded if ch.isalpha())
    if letters and _no_vowel_code(letters):
        return "no-vowel"
    if token[:1].isupper() and not token.isupper() and folded not in FUNCTION_WORDS:
        return "capitalized"
    if (
        folded not in common
        and folded not in FUNCTION_WORDS
        and len(folded) >= 4
        and folded.isalpha()
    ):
        return "uncommon"
    return None


def respell_ipa(ipa: str) -> str:
    """Turn reference IPA into a rough English respelling.

    :param ipa: espeak IPA for one term. Stress marks are ignored.
    :returns: Space-separated chunks, or an empty string when a phone is unknown.
    """
    cleaned = ipa.replace("ː", "").replace("ˈ", "").replace("ˌ", "").replace("ɹ", "r")
    chunks: list[str] = []
    for phone in ipa_phones(cleaned):
        chunk = PHONE_CHUNKS.get(phone)
        if chunk is None:
            return ""
        chunks.append(chunk)
    syllables: list[str] = []
    pending: list[str] = []
    for chunk in chunks:
        if chunk in VOWEL_CHUNKS:
            syllables.append("".join(pending) + chunk)
            pending = []
        else:
            pending.append(chunk)
    if pending:
        if syllables:
            syllables[-1] += "".join(pending)
        else:
            syllables.append("".join(pending))
    return " ".join(syllables)


def espeak_ipa(text: str) -> str:
    """Ask espeak-ng for IPA. Missing binary returns an empty string.

    :param text: Written term or chosen respelling.
    :returns: IPA text, or empty when espeak-ng is missing or fails.
    """
    binary = shutil.which("espeak-ng")
    if binary is None:
        return ""
    completed = subprocess.run(
        [binary, "-q", "--ipa", "-v", "en-us", text],
        check=False,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        return ""
    return completed.stdout.strip()


def candidates_for(
    term: str,
    existing: Entry | None,
    phonemize: Callable[[str], str],
) -> tuple[Candidate, ...]:
    """Build the respellings the page will play.

    :param term: Written form.
    :param existing: Current lexicon entry, if any.
    :param phonemize: Returns IPA for the written term, or an empty string.
    :returns: Deduped candidates, at most six, mishear kept in preference to a
        seventh espeak row.
    """
    rows: list[Candidate] = [Candidate(term, "as-written")]
    if existing is not None and existing.respelling.strip():
        rows.append(Candidate(existing.respelling.strip(), "existing"))
    split = split_identifier(term)
    if split:
        rows.append(Candidate(split, "split"))
    letters = letter_name(term)
    if letters:
        rows.append(Candidate(letters, "letters"))
    sounded = respell_ipa(phonemize(term))
    if sounded:
        rows.append(Candidate(sounded, "espeak"))
    trap = MISHEARS.get(term.casefold())
    if trap:
        rows.append(Candidate(trap, "mishear"))
    return _dedupe_candidates(rows)


def split_identifier(term: str) -> str:
    """Split code-shaped spellings into words, using dot for a dot.

    :param term: Written form.
    :returns: A respelling, or empty when it would only repeat the term.
    """
    text = term.strip()
    if re.fullmatch(r"\.[A-Za-z]{1,3}", text):
        names = [LETTER_NAMES[ch] for ch in text[1:].casefold() if ch in LETTER_NAMES]
        return "dot " + " ".join(names)
    if text.startswith("."):
        text = "dot " + text[1:]
    text = text.replace(".", " dot ").replace("_", " ").replace("-", " ")
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
    text = re.sub(r"(?<=[A-Z])(?=[A-Z][a-z])", " ", text)
    pieces: list[str] = []
    for piece in text.split():
        if _piece_as_letters(piece):
            pieces.extend(LETTER_NAMES[ch] for ch in piece.casefold() if ch in LETTER_NAMES)
        else:
            pieces.append(piece.casefold())
    joined = " ".join(pieces)
    if joined.casefold() == term.casefold():
        return ""
    return joined


def letter_name(term: str) -> str:
    """Spell a short code as letter names.

    :param term: Written form.
    :returns: Letter names, or empty when the term is an ordinary word.
    """
    if any(ch in term for ch in "._-"):
        return ""
    if not _piece_as_letters(term):
        return ""
    body = "".join(ch for ch in term.casefold() if ch.isalpha())
    return " ".join(LETTER_NAMES[ch] for ch in body if ch in LETTER_NAMES)


def _piece_as_letters(piece: str) -> bool:
    """Return whether one identifier piece is spoken as letters.

    :param piece: One whitespace-separated piece, original case.
    :returns: True when it has no vowel, or it is a short all-caps acronym.
    """
    letters = "".join(ch for ch in piece if ch.isalpha())
    if not letters:
        return False
    if _no_vowel_code(letters.casefold()):
        return True
    return letters.isupper() and len(letters) <= 6


def _no_vowel_code(letters: str) -> bool:
    """Return whether a letter run is spoken as names, including ``uvx``.

    ``u`` is a vowel, but ``uv`` and ``uvx`` are letter-name codes. ``y`` still
    counts as a vowel so ordinary words such as ``buy`` are not split.

    :param letters: Alphabetic characters, already casefolded.
    :returns: True when the scan should treat this as a no-vowel code.
    """
    if not any(vowel in letters for vowel in "aeiouy"):
        return True
    return 2 <= len(letters) <= 4 and not any(
        vowel in letters for vowel in "aeioy"
    )


def _dedupe_candidates(rows: list[Candidate]) -> tuple[Candidate, ...]:
    """Drop repeated respellings and cap the list at six.

    :param rows: Candidates in preference order.
    :returns: The rows the page shows.
    """
    kept: list[Candidate] = []
    seen: set[str] = set()
    for row in rows:
        key = row.respelling.casefold()
        if not row.respelling.strip() or key in seen:
            continue
        seen.add(key)
        kept.append(row)
    if len(kept) <= 6:
        return tuple(kept)
    without_espeak = [row for row in kept if row.source != "espeak"]
    if len(without_espeak) <= 6:
        return tuple(without_espeak[:6])
    return tuple(kept[:6])


def slug(term: str) -> str:
    """Turn a term into a directory name.

    :param term: Written form.
    :returns: Lowercase hyphenated slug.
    """
    folded = term.casefold()
    chars = [ch if ch.isalnum() else "-" for ch in folded]
    return re.sub(r"-+", "-", "".join(chars)).strip("-")


def take_id(voice_id: str, text: str) -> str:
    """Return a short id for one voiced clip.

    :param voice_id: Voice that spoke the text.
    :param text: Spoken text.
    :returns: Twelve hex characters of sha256(voice_id + newline + text).
    """
    digest = hashlib.sha256(f"{voice_id}\n{text}".encode()).hexdigest()
    return digest[:12]


def carrier_text(
    context: str,
    term: str,
    respelling: str,
    entry: Entry | None = None,
) -> str:
    """Replace the first identifier-bounded match of ``term`` in ``context``.

    :param context: Spoken line from the script.
    :param term: Written form to swap.
    :param respelling: Replacement text.
    :param entry: Lexicon entry whose match flags should be used, if any.
    :returns: The carrier sentence, or the original line when there is no match.
    """
    if entry is not None:
        pattern = _pattern(entry)
    else:
        pattern = re.compile(rf"(?<!\w){re.escape(term)}(?!\w)", re.IGNORECASE)
    for match in pattern.finditer(context):
        nxt = context[match.end() : match.end() + 1]
        if nxt in {".", "_", "-"}:
            continue
        return context[: match.start()] + respelling + context[match.end() :]
    return context


def rank_key(candidate: ScoredCandidate) -> tuple:
    """Sort key. Higher is better.

    :param candidate: One respelling with both takes.
    :returns: A tuple ``assign_ranks`` sorts descending.
    """
    carrier = next(take for take in candidate.takes if take.kind == "carrier")
    isolated = next(take for take in candidate.takes if take.kind == "isolated")
    phones = int(carrier.phoneme_ok is True) + int(isolated.phoneme_ok is True)
    return (
        0 if candidate.source == "mishear" else 1,
        phones,
        carrier.whisper_ratio,
        isolated.whisper_ratio,
    )


def assign_ranks(
    candidates: tuple[ScoredCandidate, ...],
) -> tuple[ScoredCandidate, ...]:
    """Return candidates sorted best-first with 1-based ranks.

    :param candidates: Unranked scored respellings.
    :returns: The same rows, ranked.
    """
    ordered = sorted(candidates, key=rank_key, reverse=True)
    return tuple(replace(item, rank=index) for index, item in enumerate(ordered, start=1))


def build_reviews(
    terms: tuple[ReviewTerm, ...],
    *,
    lexicon: Lexicon,
    voice_id: str,
    out_dir: Path,
    phonemize: Callable[[str], str],
    synthesize: Callable[[str, Path], None],
    transcribe: Callable[[Path], Transcript],
    decode: Callable[[Path, float, float], tuple[str, ...]] | None,
    previous: tuple[TermReview, ...] = (),
    redos: Mapping[str, tuple[str, ...]] | None = None,
) -> tuple[TermReview, ...]:
    """Voice, score, and rank candidates for each review term.

    :param terms: Words the scan queued.
    :param lexicon: Skill lexicon.
    :param voice_id: Voice that will speak the takes.
    :param out_dir: Review directory. WAV paths are relative to this.
    :param phonemize: Returns IPA for the written term.
    :param synthesize: Writes a WAV for ``(text, path)``.
    :param transcribe: Returns a transcript for a WAV.
    :param decode: Returns phones for a span, or None to skip phonemes.
    :param previous: Earlier reviews whose clips can be reused.
    :param redos: Extra respellings Eric typed, keyed by casefolded term.
    :returns: Ranked reviews ready to dump.
    """
    reused = _previous_takes(previous)
    extras = redos or {}
    reviews: list[TermReview] = []
    for term in terms:
        existing = lexicon.get(term.term)
        rows = list(candidates_for(term.term, existing, phonemize))
        for spelling in extras.get(term.term.casefold(), ()):
            rows.append(Candidate(spelling, "redo"))
        cands = _dedupe_candidates(rows)
        reference_ipa = phonemize(term.term)
        scored: list[ScoredCandidate] = []
        for cand in cands:
            isolated_text = cand.respelling
            carrier = carrier_text(
                term.context, term.term, cand.respelling, existing
            )
            isolated = _score_take(
                kind="isolated",
                text=isolated_text,
                term=term.term,
                voice_id=voice_id,
                out_dir=out_dir,
                reference_ipa=reference_ipa,
                synthesize=synthesize,
                transcribe=transcribe,
                decode=decode,
                reused=reused,
            )
            carrier_take = _score_take(
                kind="carrier",
                text=carrier,
                term=term.term,
                voice_id=voice_id,
                out_dir=out_dir,
                reference_ipa=reference_ipa,
                synthesize=synthesize,
                transcribe=transcribe,
                decode=decode,
                reused=reused,
                span_term=cand.respelling,
            )
            scored.append(
                ScoredCandidate(
                    cand.respelling,
                    cand.source,
                    0,
                    (isolated, carrier_take),
                )
            )
        reviews.append(
            TermReview(
                term=term.term,
                reason=term.reason,
                context=term.context,
                beat_index=term.beat_index,
                reference_ipa=reference_ipa,
                voice_id=voice_id,
                candidates=assign_ranks(tuple(scored)),
            )
        )
    return tuple(reviews)


def silent_reviews(
    terms: tuple[ReviewTerm, ...],
    *,
    lexicon: Lexicon,
    voice_id: str,
    phonemize: Callable[[str], str],
    redos: Mapping[str, tuple[str, ...]] | None = None,
) -> tuple[TermReview, ...]:
    """Build a review with candidates but no audio.

    :param terms: Words the scan queued.
    :param lexicon: Skill lexicon.
    :param voice_id: Voice id recorded on the manifest.
    :param phonemize: Returns IPA for the written term.
    :param redos: Extra respellings Eric typed, keyed by casefolded term.
    :returns: Reviews whose takes are empty.
    """
    extras = redos or {}
    reviews: list[TermReview] = []
    for term in terms:
        existing = lexicon.get(term.term)
        rows = list(candidates_for(term.term, existing, phonemize))
        for spelling in extras.get(term.term.casefold(), ()):
            rows.append(Candidate(spelling, "redo"))
        cands = _dedupe_candidates(rows)
        scored = tuple(
            ScoredCandidate(item.respelling, item.source, index, ())
            for index, item in enumerate(cands, start=1)
        )
        reviews.append(
            TermReview(
                term=term.term,
                reason=term.reason,
                context=term.context,
                beat_index=term.beat_index,
                reference_ipa=phonemize(term.term),
                voice_id=voice_id,
                candidates=scored,
            )
        )
    return tuple(reviews)


def _previous_takes(previous: tuple[TermReview, ...]) -> dict[str, TakeScore]:
    """Index earlier takes by relative wav path.

    :param previous: Reviews from an existing manifest.
    :returns: Path to take.
    """
    found: dict[str, TakeScore] = {}
    for review in previous:
        for cand in review.candidates:
            for take in cand.takes:
                found[take.wav] = take
    return found


def _score_take(
    *,
    kind: str,
    text: str,
    term: str,
    voice_id: str,
    out_dir: Path,
    reference_ipa: str,
    synthesize: Callable[[str, Path], None],
    transcribe: Callable[[Path], Transcript],
    decode: Callable[[Path, float, float], tuple[str, ...]] | None,
    reused: dict[str, TakeScore],
    span_term: str | None = None,
) -> TakeScore:
    """Voice one clip, or reuse it, and score Whisper plus phonemes.

    :param kind: ``isolated`` or ``carrier``.
    :param text: Spoken text.
    :param term: Written form, used for the directory slug.
    :param voice_id: Voice that speaks the clip.
    :param out_dir: Review directory.
    :param reference_ipa: Phoneme target for every candidate of this term.
    :param synthesize: Writes the WAV.
    :param transcribe: Scores the WAV with Whisper.
    :param decode: Phoneme decoder, or None.
    :param reused: Earlier takes keyed by relative path.
    :param span_term: Carrier respelling used to find the phoneme span.
    :returns: The scored take.
    """
    relative = f"terms/{slug(term)}/{kind}-{take_id(voice_id, text)}.wav"
    dest = out_dir / relative
    previous = reused.get(relative)
    if previous is not None and dest.is_file():
        return previous
    dest.parent.mkdir(parents=True, exist_ok=True)
    synthesize(text, dest)
    transcript = transcribe(dest)
    alignment = score_alignment(transcript.text, spoken=text, respelled=text)
    phoneme_ok: bool | None
    if decode is None:
        phoneme_ok = None
    elif kind == "isolated":
        phones = decode(dest, 0.0, 1e9)
        phoneme_ok = phones_match(phones, reference_ipa)
    else:
        span = select_span(transcript.words, span_term or text)
        if span is None:
            phoneme_ok = False
        else:
            phones = decode(dest, span[0], span[1])
            phoneme_ok = phones_match(phones, reference_ipa)
    return TakeScore(
        kind,
        text,
        relative,
        alignment.ratio,
        phoneme_ok,
        transcript.text,
    )


def merge_decisions(
    lexicon: Lexicon,
    decisions: Sequence[Mapping[str, object]],
    manifest: tuple[TermReview, ...],
    *,
    updated: str,
    phonemize: Callable[[str], str],
    arpabet: Callable[[str], str],
) -> tuple[Lexicon, tuple[str, ...]]:
    """Write only tapped readings into the lexicon.

    :param lexicon: Current skill lexicon.
    :param decisions: Rows from ``decisions.json``.
    :param manifest: Voiced candidates Eric heard.
    :param updated: Date stamp, ``YYYY-MM-DD``.
    :param phonemize: IPA of the chosen respelling.
    :param arpabet: CMU string of the chosen respelling, or empty.
    :returns: The lexicon to keep, and one message per decision.
    :raises LexiconError: A choice is invalid or a respelling was never voiced.
    """
    by_term = {item.term.casefold(): item for item in manifest}
    pending: list[tuple[str, str, str, str, TermReview | None]] = []
    for raw in decisions:
        term = str(raw.get("term", "")).strip()
        choice = str(raw.get("choice", "")).strip()
        respelling = str(raw.get("respelling", "")).strip()
        source = str(raw.get("source", "")).strip()
        if not term:
            raise LexiconError("Decision is missing a term.")
        if choice not in {"candidate", "redo"}:
            raise LexiconError(f"Unknown choice {choice!r} for {term}.")
        review = by_term.get(term.casefold())
        if choice == "candidate":
            if not respelling:
                raise LexiconError(f"Empty candidate respelling for {term}.")
            if review is None:
                raise LexiconError(f"{term} is not in the review manifest.")
            allowed = {cand.respelling for cand in review.candidates}
            if respelling not in allowed:
                raise LexiconError(f"{respelling!r} was not voiced for {term}.")
        pending.append((choice, term, respelling, source, review))

    messages: list[str] = []
    current = lexicon
    for choice, term, respelling, source, review in pending:
        if choice == "redo":
            if not respelling:
                messages.append(f"redo {term}: empty respelling, not written")
            else:
                messages.append(f"redo {term}: not written")
            continue
        assert review is not None
        incoming = _confirmed_entry(
            current,
            review,
            term=term,
            respelling=respelling,
            source=source,
            updated=updated,
            phonemize=phonemize,
            arpabet=arpabet,
        )
        existing = current.get(term)
        if existing is not None and _same_confirmation(existing, incoming):
            messages.append(f"unchanged {term}")
            continue
        if existing is None:
            current = current.add(incoming, updated=updated)
        else:
            current = current.correct(
                existing.term,
                updated=updated,
                cmu=incoming.cmu,
                respelling=incoming.respelling,
                ipa=incoming.ipa,
                note=incoming.note,
                verified=True,
                misheard=incoming.misheard,
                confirmed_by=incoming.confirmed_by,
                confirmed_on=incoming.confirmed_on,
            )
        messages.append(f"confirmed {term}")
    return current, tuple(messages)


def _same_confirmation(existing: Entry, incoming: Entry) -> bool:
    """Return whether a pick is already stored.

    :param existing: Lexicon entry on disk.
    :param incoming: Entry the pick would write.
    :returns: True when confirmation fields already match.
    """
    return (
        existing.confirmed_by == incoming.confirmed_by
        and existing.confirmed_on == incoming.confirmed_on
        and existing.respelling == incoming.respelling
        and existing.ipa == incoming.ipa
        and existing.cmu == incoming.cmu
    )


def _confirmed_entry(
    lexicon: Lexicon,
    review: TermReview,
    *,
    term: str,
    respelling: str,
    source: str,
    updated: str,
    phonemize: Callable[[str], str],
    arpabet: Callable[[str], str],
) -> Entry:
    """Build the lexicon row for a tapped candidate.

    :param lexicon: Current lexicon.
    :param review: Manifest row for this term.
    :param term: Written form.
    :param respelling: The pick.
    :param source: Candidate source label.
    :param updated: Confirmation date.
    :param phonemize: IPA of the respelling.
    :param arpabet: CMU of the respelling.
    :returns: A confirmed entry. ``cmu`` is empty when ARPAbet is unusable.
    """
    ipa = phonemize(respelling)
    if not ipa:
        ipa = review.reference_ipa
    try:
        cmu = validate_cmu(arpabet(respelling))
    except LexiconError:
        cmu = ""
    misheard = ""
    for cand in review.candidates:
        if cand.source == "mishear" and cand.respelling != respelling:
            misheard = cand.respelling
            break
    existing = lexicon.get(term)
    match = existing.match if existing is not None else "insensitive"
    stored_term = existing.term if existing is not None else term
    return Entry(
        term=stored_term,
        cmu=cmu,
        respelling=respelling,
        ipa=ipa,
        note=(
            f"Confirmed by Eric on {updated} from the lexicon review ({source})."
        ),
        match=match,
        verified=True,
        misheard=misheard,
        confirmed_by="eric",
        confirmed_on=updated,
    )


def dump_manifest(
    reviews: tuple[TermReview, ...],
    voice: str,
    path: Path,
) -> None:
    """Write the review manifest.

    :param reviews: Ranked terms.
    :param voice: Voice id.
    :param path: Destination JSON.
    """
    payload = {
        "version": 1,
        "voice": voice,
        "terms": [_dump_term(item) for item in reviews],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def load_manifest(path: Path) -> tuple[TermReview, ...]:
    """Load a review manifest.

    :param path: JSON written by :func:`dump_manifest`.
    :returns: Term reviews.
    :raises LexiconError: The file is missing or invalid.
    """
    if not path.is_file():
        raise LexiconError(f"Review manifest not found: {path}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise LexiconError(f"Review manifest is not valid JSON: {path}") from exc
    if not isinstance(raw, dict):
        raise LexiconError("Review manifest root must be an object.")
    voice = str(raw.get("voice", ""))
    terms = raw.get("terms")
    if not isinstance(terms, list):
        raise LexiconError("Review manifest terms must be a list.")
    return tuple(_load_term(item, voice) for item in terms)


def dump_decisions(payload: Mapping[str, object], path: Path) -> None:
    """Write Eric's taps.

    :param payload: Object with ``version``, ``voice``, and ``decisions``.
    :param path: Destination JSON.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(dict(payload), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def load_decisions(path: Path) -> tuple[dict[str, object], ...]:
    """Load a decisions file.

    :param path: JSON written by the review page.
    :returns: Decision objects.
    :raises LexiconError: The file is missing or invalid.
    """
    if not path.is_file():
        raise LexiconError(f"Decisions not found: {path}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise LexiconError(f"Decisions are not valid JSON: {path}") from exc
    if not isinstance(raw, dict) or not isinstance(raw.get("decisions"), list):
        raise LexiconError("Decisions must be an object with a decisions list.")
    return tuple(item for item in raw["decisions"] if isinstance(item, dict))


def legal_respellings(reviews: tuple[TermReview, ...]) -> dict[str, set[str]]:
    """Map each term to the respellings that were voiced.

    :param reviews: Manifest rows.
    :returns: Casefolded term to respelling set.
    """
    allowed: dict[str, set[str]] = {}
    for item in reviews:
        allowed[item.term.casefold()] = {cand.respelling for cand in item.candidates}
    return allowed


def _dump_term(item: TermReview) -> dict[str, object]:
    """Serialize one term review.

    :param item: Ranked term.
    :returns: JSON object.
    """
    return {
        "term": item.term,
        "reason": item.reason,
        "context": item.context,
        "beat_index": item.beat_index,
        "reference_ipa": item.reference_ipa,
        "candidates": [
            {
                "respelling": cand.respelling,
                "source": cand.source,
                "rank": cand.rank,
                "takes": [
                    {
                        "kind": take.kind,
                        "text": take.text,
                        "wav": take.wav,
                        "whisper_ratio": take.whisper_ratio,
                        "phoneme_ok": take.phoneme_ok,
                        "transcript": take.transcript,
                    }
                    for take in cand.takes
                ],
            }
            for cand in item.candidates
        ],
    }


def _load_term(raw: object, voice: str) -> TermReview:
    """Build one term review from JSON.

    :param raw: Decoded object.
    :param voice: Voice id from the manifest root.
    :returns: A term review.
    :raises LexiconError: The object is not a term review.
    """
    if not isinstance(raw, dict):
        raise LexiconError("Each manifest term must be an object.")
    term = raw.get("term")
    if not isinstance(term, str) or not term:
        raise LexiconError("Manifest term must be a string.")
    candidates_raw = raw.get("candidates", [])
    if not isinstance(candidates_raw, list):
        raise LexiconError(f"candidates must be a list for {term}.")
    cands: list[ScoredCandidate] = []
    for cand in candidates_raw:
        if not isinstance(cand, dict):
            raise LexiconError(f"Each candidate must be an object for {term}.")
        takes_raw = cand.get("takes", [])
        if not isinstance(takes_raw, list):
            raise LexiconError(f"takes must be a list for {term}.")
        takes = tuple(_load_take(take) for take in takes_raw)
        cands.append(
            ScoredCandidate(
                str(cand.get("respelling", "")),
                str(cand.get("source", "")),
                int(cand.get("rank", 0) or 0),
                takes,
            )
        )
    return TermReview(
        term=term,
        reason=str(raw.get("reason", "")),
        context=str(raw.get("context", "")),
        beat_index=int(raw.get("beat_index", 0) or 0),
        reference_ipa=str(raw.get("reference_ipa", "")),
        voice_id=voice,
        candidates=tuple(cands),
    )


def _load_take(raw: object) -> TakeScore:
    """Build one take from JSON.

    :param raw: Decoded object.
    :returns: A take score.
    :raises LexiconError: The object is not a take.
    """
    if not isinstance(raw, dict):
        raise LexiconError("Each take must be an object.")
    phoneme = raw.get("phoneme_ok")
    if phoneme is not None and not isinstance(phoneme, bool):
        raise LexiconError("phoneme_ok must be a boolean or null.")
    return TakeScore(
        str(raw.get("kind", "")),
        str(raw.get("text", "")),
        str(raw.get("wav", "")),
        float(raw.get("whisper_ratio", 0.0) or 0.0),
        phoneme,
        str(raw.get("transcript", "")),
    )
