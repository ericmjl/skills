"""Scanner tests. No TTS and no word-list download."""

from __future__ import annotations

from pathlib import Path

import pytest
from lexicon_candidates import (
    HOMOGRAPHS,
    ReviewTerm,
    ScoredCandidate,
    TakeScore,
    TermReview,
    assign_ranks,
    build_reviews,
    candidates_for,
    carrier_text,
    load_common_words,
    merge_decisions,
    scan_terms,
)
from normalize import Entry, Lexicon, LexiconError, dump_lexicon, load_lexicon
from pronunciation_qa import Transcript, WordSpan
from timeline import parse_script

SKILL = Path(__file__).resolve().parents[1]
COMMON = frozenset(
    {
        "so",
        "you",
        "write",
        "tests",
        "every",
        "project",
        "gets",
        "its",
        "own",
        "with",
        "the",
        "notebook",
    }
)


def _script(spoken: str) -> str:
    return f"""# Artifact

A notebook

# Voice

eric

# Beats

## Beat 0

- join: none
- spoken: {spoken}
- visual: A notebook.
- number: none
- source: none
- delta: none
"""


def _scored(
    respelling: str, source: str, *, carrier_ratio: float, phone: bool
) -> ScoredCandidate:
    isolated = TakeScore("isolated", respelling, "isolated.wav", 0.2, phone, respelling)
    carrier = TakeScore(
        "carrier", respelling, "carrier.wav", carrier_ratio, phone, respelling
    )
    return ScoredCandidate(respelling, source, 0, (isolated, carrier))


def _write_silence(path: Path) -> None:
    import wave

    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(b"\x00\x00" * 800)


def test_scan_skips_confirmed_pixi_and_keeps_unconfirmed_pytest() -> None:
    """pixi is confirmed. pytest is in the lexicon and still needs an ear."""
    script = parse_script(_script("So you write pytest tests with pixi."))
    found = scan_terms(script, load_lexicon(SKILL / "lexicon.json"), COMMON)
    terms = [item.term for item in found]
    assert "pytest" in terms
    assert "pixi" not in terms
    pytest_row = next(item for item in found if item.term == "pytest")
    assert pytest_row.reason == "unconfirmed-entry"
    assert pytest_row.beat_index == 0
    assert "pytest" in pytest_row.context


def test_scan_finds_marimo_uvx_socratic_kernel_and_append_only() -> None:
    """The words that started this work show up, and ordinary words do not."""
    spoken = (
        "So marimo keeps uvx and Socratic kernel notes in an append-only log "
        "for the project."
    )
    script = parse_script(_script(spoken))
    empty = Lexicon(version=1, updated="2026-11-20", entries=())
    found = {item.term: item.reason for item in scan_terms(script, empty, COMMON)}
    assert found["marimo"] == "uncommon"
    assert found["uvx"] == "no-vowel"
    assert found["Socratic"] == "capitalized"
    assert found["kernel"] == "homograph"
    assert found["append-only"] == "hyphenated"
    assert "project" not in found
    assert "notebook" not in found


def test_scan_does_not_split_a_longer_lexicon_hit() -> None:
    """pixi.lock is one row. The confirmed word pixi is not a second row."""
    script = parse_script(_script("So you commit pixi.lock today."))
    found = scan_terms(script, load_lexicon(SKILL / "lexicon.json"), COMMON)
    terms = [item.term for item in found]
    assert "pixi.lock" in terms
    assert "pixi" not in terms


def test_also_adds_a_word_the_heuristic_missed() -> None:
    """--also queues a spoken word even when it looks ordinary."""
    script = parse_script(_script("So you write tests."))
    empty = Lexicon(version=1, updated="2026-11-20", entries=())
    found = scan_terms(script, empty, COMMON, also=("tests",))
    assert [item.term for item in found] == ["tests"]
    assert found[0].reason == "also"


def test_confirmed_also_is_skipped(tmp_path: Path) -> None:
    """A confirmed entry is not queued when the same string is passed to --also."""
    path = tmp_path / "lexicon.json"
    dump_lexicon(
        Lexicon(
            version=1,
            updated="2026-11-20",
            entries=(
                Entry(
                    term="tests",
                    respelling="tests",
                    verified=True,
                    confirmed_by="eric",
                    confirmed_on="2026-12-01",
                ),
            ),
        ),
        path,
    )
    script = parse_script(_script("So you write tests."))
    found = scan_terms(script, load_lexicon(path), COMMON, also=("tests",))
    assert found == ()


def test_shipped_common_words_hide_project_and_not_marimo() -> None:
    """The frequency file is a filter. It is not a pronunciation lexicon."""
    words = load_common_words(SKILL / "references" / "common-words.txt")
    assert "project" in words
    assert "environment" in words
    assert "marimo" not in words
    assert "uvx" not in words
    assert len(words) >= 4000


def test_homograph_table_includes_kernel_and_live() -> None:
    """The trap Eric named is in the table the page can show."""
    assert "kernel" in HOMOGRAPHS
    assert "colonel" in HOMOGRAPHS["kernel"]
    assert "live" in HOMOGRAPHS


def test_respellings_follow_lexicon_habits_and_espeak() -> None:
    """Identifiers split, short codes get letter names, espeak adds one more."""

    def phonemize(text: str) -> str:
        if text == "marimo":
            return "m ə r i m oʊ"
        return ""

    marimo = candidates_for("marimo", None, phonemize)
    spellings = [item.respelling for item in marimo]
    assert spellings[0] == "marimo"
    assert "muh ree moh" in spellings
    assert marimo[-1].source == "espeak"

    uvx = [item.respelling for item in candidates_for("uvx", None, phonemize)]
    assert "you vee eks" in uvx

    dotted = [item.respelling for item in candidates_for(".env", None, phonemize)]
    assert "dot ee en vee" in dotted

    split = [
        item.respelling for item in candidates_for("append-only", None, phonemize)
    ]
    assert "append only" in split

    named = [
        item.respelling
        for item in candidates_for("load_customer_data", None, phonemize)
    ]
    assert "load customer data" in named


def test_existing_respelling_and_kernel_trap_are_candidates() -> None:
    """The current guess stays, and colonel is labeled as the mishear."""
    existing = Entry("kernel", respelling="kernel", cmu="[K] [ER1] [N] [AH0] [L]")
    rows = candidates_for("kernel", existing, lambda _text: "")
    sources = {item.respelling: item.source for item in rows}
    assert sources["kernel"] == "as-written"
    assert sources["colonel"] == "mishear"


def test_unknown_ipa_phone_does_not_invent_a_respelling() -> None:
    """A phone the chunk map does not know drops the espeak candidate."""
    rows = candidates_for("marimo", None, lambda _text: "m ʘ")
    assert all(item.source != "espeak" for item in rows)


def test_csv_is_letter_named() -> None:
    """CSV follows the lexicon habit of see ess vee."""
    spellings = [
        item.respelling for item in candidates_for("CSV", None, lambda _text: "")
    ]
    assert "see ess vee" in spellings


def test_rank_puts_the_mishear_last_even_when_its_score_is_higher() -> None:
    """colonel can score well and still sit under the real candidates."""
    good = _scored("kernel", "as-written", carrier_ratio=0.4, phone=False)
    trap = _scored("colonel", "mishear", carrier_ratio=0.99, phone=True)
    ranked = assign_ranks((trap, good))
    assert [item.respelling for item in ranked] == ["kernel", "colonel"]
    assert ranked[0].rank == 1
    assert ranked[1].rank == 2


def test_carrier_replaces_the_term_and_not_a_longer_word() -> None:
    """The script sentence is the carrier. The term is swapped once."""
    assert carrier_text("So marimo keeps the notebook.", "marimo", "muh ree moh") == (
        "So muh ree moh keeps the notebook."
    )
    assert carrier_text("Commit pixi.lock today.", "pixi", "pixie") == (
        "Commit pixi.lock today."
    )


def test_build_reuses_an_existing_wav_and_voices_a_new_respelling(
    tmp_path: Path,
) -> None:
    """A second run does not call TTS for a clip that is already on disk."""
    calls: list[str] = []

    def synthesize(text: str, wav_path: Path) -> None:
        calls.append(text)
        _write_silence(wav_path)

    def transcribe(path: Path) -> Transcript:
        return Transcript(text="muh ree moh", words=(WordSpan("muh", 0.0, 0.2),))

    term = ReviewTerm("marimo", "uncommon", "So marimo keeps it.", 0)
    first = build_reviews(
        (term,),
        lexicon=Lexicon(version=1, updated="2026-11-20", entries=()),
        voice_id="eric",
        out_dir=tmp_path,
        phonemize=lambda text: "m ə r i m oʊ" if text == "marimo" else "",
        synthesize=synthesize,
        transcribe=transcribe,
        decode=lambda _path, _start, _end: ("m", "ə"),
    )
    assert calls
    assert first[0].reference_ipa == "m ə r i m oʊ"
    assert first[0].candidates[0].rank == 1
    voiced = len(calls)
    again = build_reviews(
        (term,),
        lexicon=Lexicon(version=1, updated="2026-11-20", entries=()),
        voice_id="eric",
        out_dir=tmp_path,
        phonemize=lambda text: "m ə r i m oʊ" if text == "marimo" else "",
        synthesize=synthesize,
        transcribe=transcribe,
        decode=None,
        previous=first,
    )
    assert len(calls) == voiced
    assert again[0].candidates


def test_candidate_module_does_not_import_models() -> None:
    """The scanner module stays importable on a machine with no GPU stack."""
    import ast

    source = (SKILL / "scripts" / "lexicon_candidates.py").read_text(
        encoding="utf-8"
    )
    tree = ast.parse(source)
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
    assert names.isdisjoint({"torch", "whisper", "transformers"})


def test_merge_confirms_only_the_tapped_respelling() -> None:
    """A candidate pick is confirmed. A redo is not written."""
    lexicon = Lexicon(version=6, updated="2026-11-20", entries=())
    manifest = (
        TermReview(
            term="marimo",
            reason="uncommon",
            context="So marimo keeps it.",
            beat_index=0,
            reference_ipa="m ə r i m oʊ",
            voice_id="eric",
            candidates=(
                ScoredCandidate("muh ree moh", "espeak", 1, ()),
                ScoredCandidate("marimo", "as-written", 2, ()),
            ),
        ),
        TermReview(
            term="kernel",
            reason="homograph",
            context="The kernel waits.",
            beat_index=1,
            reference_ipa="",
            voice_id="eric",
            candidates=(
                ScoredCandidate("kernel", "as-written", 1, ()),
                ScoredCandidate("colonel", "mishear", 2, ()),
            ),
        ),
    )
    decisions = (
        {
            "term": "marimo",
            "choice": "candidate",
            "respelling": "muh ree moh",
            "source": "espeak",
        },
        {"term": "kernel", "choice": "redo", "respelling": "ker nel"},
    )
    revised, messages = merge_decisions(
        lexicon,
        decisions,
        manifest,
        updated="2026-12-01",
        phonemize=lambda text: "m uh r ee m oh" if text == "muh ree moh" else "",
        arpabet=lambda _text: "",
    )
    assert revised.version == 7
    saved = revised.get("marimo")
    assert saved is not None
    assert saved.respelling == "muh ree moh"
    assert saved.confirmed_by == "eric"
    assert saved.confirmed_on == "2026-12-01"
    assert saved.verified is True
    assert saved.ipa == "m uh r ee m oh"
    assert revised.get("kernel") is None
    assert any(item.startswith("redo kernel") for item in messages)
    again, _notes = merge_decisions(
        revised,
        decisions[:1],
        manifest[:1],
        updated="2026-12-01",
        phonemize=lambda text: "m uh r ee m oh" if text == "muh ree moh" else "",
        arpabet=lambda _text: "",
    )
    assert again.version == revised.version


def test_merge_rejects_a_respelling_eric_did_not_hear() -> None:
    """A candidate that was never voiced cannot become a confirmed entry."""
    lexicon = Lexicon(version=6, updated="2026-11-20", entries=())
    manifest = (
        TermReview(
            term="marimo",
            reason="uncommon",
            context="So marimo keeps it.",
            beat_index=0,
            reference_ipa="",
            voice_id="eric",
            candidates=(ScoredCandidate("marimo", "as-written", 1, ()),),
        ),
    )
    decisions = (
        {
            "term": "marimo",
            "choice": "candidate",
            "respelling": "mah ree moe",
            "source": "redo",
        },
    )
    with pytest.raises(LexiconError):
        merge_decisions(
            lexicon,
            decisions,
            manifest,
            updated="2026-12-01",
            phonemize=lambda _text: "",
            arpabet=lambda _text: "",
        )


def test_merge_stores_the_colonel_trap_as_misheard() -> None:
    """Picking kernel records colonel as the forced-decoding competitor."""
    lexicon = Lexicon(version=6, updated="2026-11-20", entries=())
    manifest = (
        TermReview(
            term="kernel",
            reason="homograph",
            context="The kernel waits.",
            beat_index=1,
            reference_ipa="k ɜ n ə l",
            voice_id="eric",
            candidates=(
                ScoredCandidate("kernel", "as-written", 1, ()),
                ScoredCandidate("colonel", "mishear", 2, ()),
            ),
        ),
    )
    revised, _messages = merge_decisions(
        lexicon,
        (
            {
                "term": "kernel",
                "choice": "candidate",
                "respelling": "kernel",
                "source": "as-written",
            },
        ),
        manifest,
        updated="2026-12-01",
        phonemize=lambda _text: "",
        arpabet=lambda _text: "[K] [ER1] [N] [AH0] [L]",
    )
    saved = revised.get("kernel")
    assert saved is not None
    assert saved.misheard == "colonel"
    assert saved.cmu == "[K] [ER1] [N] [AH0] [L]"
    assert saved.ipa == "k ɜ n ə l"
