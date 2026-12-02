#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["typer>=0.12", "pyyaml>=6", "loguru>=0.7"]
# ///
"""Scan a script, voice unconfirmed words, and merge Eric's picks.

Run from the repo root:

    uv run skills/explainer-video/scripts/lexicon_review.py build PROJECT
    uv run skills/explainer-video/scripts/lexicon_review.py serve PROJECT
    uv run skills/explainer-video/scripts/lexicon_review.py merge PROJECT

``build --no-voice`` writes the page without importing a TTS model.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from datetime import date
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

import typer
from loguru import logger

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lexicon_candidates import (
    TakeScore,
    TermReview,
    build_reviews,
    dump_decisions,
    dump_manifest,
    espeak_ipa,
    legal_respellings,
    load_common_words,
    load_decisions,
    load_manifest,
    merge_decisions,
    scan_terms,
    silent_reviews,
)
from normalize import LexiconError, dump_lexicon, load_lexicon
from pronunciation_qa import PronunciationQAError, Transcript
from timeline import ScriptError, parse_script
from voices import VoiceError, get_voice, load_registry

SKILL_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LEXICON = SKILL_ROOT / "lexicon.json"
DEFAULT_VOICES = SKILL_ROOT / "voices.yaml"
DEFAULT_COMMON = SKILL_ROOT / "references" / "common-words.txt"
PAGE_TEMPLATE = Path(__file__).resolve().parent / "review_page.html"
DEFAULT_PORT = 8766
BODY_LIMIT = 1024 * 1024

app = typer.Typer(add_completion=False, no_args_is_help=True)
logger.remove()
logger.add(sys.stderr, format="{message}")


def listen_host(requested: str) -> str:
    """Pick the address the review page binds.

    :param requested: ``auto`` looks up Tailscale. Any other string is used as-is.
    :returns: An IPv4 address.
    """
    if requested != "auto":
        return requested
    binary = shutil.which("tailscale")
    if binary is None:
        return "127.0.0.1"
    completed = subprocess.run(
        [binary, "ip", "-4"],
        check=False,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        return "127.0.0.1"
    lines = [line.strip() for line in completed.stdout.splitlines() if line.strip()]
    if not lines:
        return "127.0.0.1"
    return lines[0]


def render_page(reviews: tuple[TermReview, ...], voice: str) -> str:
    """Fill the HTML shell with one section per term.

    :param reviews: Ranked terms. Takes may be empty.
    :param voice: Voice id stored on ``data-voice``.
    :returns: An HTML document. No radio is pre-selected.
    """
    shell = PAGE_TEMPLATE.read_text(encoding="utf-8")
    sections = "\n".join(_render_term(item) for item in reviews)
    return shell.replace("__VOICE__", escape(voice, quote=True)).replace(
        "__SECTIONS__", sections
    )


def serve_review(root: Path, host: str, port: int) -> ThreadingHTTPServer:
    """Serve the review directory and accept ``POST /decisions``.

    :param root: Directory with ``index.html`` and ``manifest.json``.
    :param host: Bind address.
    :param port: Bind port. ``0`` asks the OS for a free port.
    :returns: A started threaded server.
    """
    root_resolved = root.resolve()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            target = _inside(root_resolved, unquote(urlparse(self.path).path))
            if target is None:
                self.send_error(404)
                return
            data = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", _content_type(target))
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self) -> None:
            if urlparse(self.path).path != "/decisions":
                self.send_error(404)
                return
            length = self.headers.get("Content-Length")
            try:
                size = int(length) if length else 0
            except ValueError:
                self.send_error(400)
                return
            if size <= 0 or size > BODY_LIMIT:
                self.send_error(400)
                return
            body = self.rfile.read(size)
            try:
                payload = json.loads(body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self.send_error(400)
                return
            try:
                _validate_payload(payload, root_resolved)
            except LexiconError:
                self.send_error(400)
                return
            dump_decisions(payload, root_resolved / "decisions.json")
            self.send_response(204)
            self.end_headers()

        def log_message(self, fmt: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer((host, port), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def _inside(root: Path, url_path: str) -> Path | None:
    """Resolve a URL path inside ``root``, or return None.

    :param root: Review directory.
    :param url_path: Request path.
    :returns: An existing file, or None when the path escapes or is missing.
    """
    relative = url_path.lstrip("/")
    if relative in {"", "index.html"}:
        candidate = (root / "index.html").resolve()
    else:
        candidate = (root / relative).resolve()
    root_resolved = root.resolve()
    if not candidate.is_relative_to(root_resolved) or not candidate.is_file():
        return None
    return candidate


def _content_type(path: Path) -> str:
    """Guess a Content-Type for a review file.

    :param path: File on disk.
    :returns: A MIME type.
    """
    if path.suffix == ".html":
        return "text/html; charset=utf-8"
    if path.suffix == ".wav":
        return "audio/wav"
    if path.suffix == ".json":
        return "application/json; charset=utf-8"
    return "application/octet-stream"


def _validate_payload(payload: object, root: Path) -> None:
    """Reject a POST body that is not a legal decisions file.

    :param payload: Decoded JSON.
    :param root: Review directory holding ``manifest.json``.
    :raises LexiconError: The body cannot be saved.
    """
    if not isinstance(payload, dict):
        raise LexiconError("Decisions root must be an object.")
    rows = payload.get("decisions")
    if not isinstance(rows, list):
        raise LexiconError("Decisions must be a list.")
    manifest_path = root / "manifest.json"
    reviews = load_manifest(manifest_path)
    allowed = legal_respellings(reviews)
    for row in rows:
        if not isinstance(row, dict):
            raise LexiconError("Each decision must be an object.")
        choice = str(row.get("choice", ""))
        term = str(row.get("term", "")).strip()
        respelling = str(row.get("respelling", "")).strip()
        if choice == "candidate":
            if term.casefold() not in allowed:
                raise LexiconError(f"{term} is not in the review manifest.")
            if respelling not in allowed[term.casefold()]:
                raise LexiconError(f"{respelling!r} was not voiced for {term}.")
        elif choice != "redo":
            raise LexiconError(f"Unknown choice {choice!r}.")


def _render_term(item: TermReview) -> str:
    """Render one term's section.

    :param item: A ranked term review.
    :returns: HTML.
    """
    name = escape(item.term, quote=True)
    reason = escape(item.reason)
    context = escape(item.context)
    blocks = [
        f'<section class="term" data-term="{name}">',
        f"<h2>{escape(item.term)}</h2>",
        f"<p>Reason: {reason}. Beat {item.beat_index}.</p>",
        f"<p>{context}</p>",
    ]
    radio_name = f"term-{name}"
    for cand in item.candidates:
        spelling = escape(cand.respelling, quote=True)
        source = escape(cand.source, quote=True)
        blocks.append(
            "<label>"
            f'<input type="radio" name="{radio_name}" '
            f'data-respelling="{spelling}" data-source="{source}"> '
            f"{escape(cand.respelling)} ({escape(cand.source)}, rank {cand.rank})"
            "</label>"
        )
        if not cand.takes:
            blocks.append("<p>No audio yet.</p>")
        for take in cand.takes:
            label = "Word alone" if take.kind == "isolated" else "In the sentence"
            src = escape(take.wav, quote=True)
            blocks.append('<div class="take">')
            blocks.append(f"<span>{label}</span>")
            blocks.append(f'<audio controls src="{src}"></audio>')
            blocks.append(f"<p>{_score_line(take)}</p>")
            blocks.append("</div>")
    blocks.append(
        f'<label><input type="radio" name="{radio_name}" value="redo"> '
        "None of these</label>"
    )
    blocks.append(
        f'<input type="text" aria-label="Your respelling for {name}">'
    )
    blocks.append("</section>")
    return "\n".join(blocks)


def _score_line(take: TakeScore) -> str:
    """Describe Whisper and phoneme scores for a take.

    :param take: Isolated or carrier clip.
    :returns: A short status line.
    """
    if take.phoneme_ok is True:
        phones = "phoneme match"
    elif take.phoneme_ok is False:
        phones = "phoneme miss"
    else:
        phones = "phoneme skipped"
    return f"whisper {take.whisper_ratio:.2f}, {phones}"


def _review_dir(project: Path) -> Path:
    """Return the review directory for a project.

    :param project: Project root.
    :returns: ``PROJECT/audio/lexicon-review``.
    """
    return project / "audio" / "lexicon-review"


def _redos(review_dir: Path) -> dict[str, tuple[str, ...]]:
    """Collect redo respellings from a previous decisions file.

    :param review_dir: Review directory.
    :returns: Casefolded term to typed respellings.
    """
    path = review_dir / "decisions.json"
    if not path.is_file():
        return {}
    try:
        rows = load_decisions(path)
    except LexiconError:
        return {}
    collected: dict[str, list[str]] = {}
    for row in rows:
        if str(row.get("choice", "")) != "redo":
            continue
        term = str(row.get("term", "")).strip()
        spelling = str(row.get("respelling", "")).strip()
        if not term or not spelling:
            continue
        collected.setdefault(term.casefold(), []).append(spelling)
    return {key: tuple(values) for key, values in collected.items()}


def _speak_with(record: dict[str, object]) -> Callable[[str, Path], None]:
    """Bind the configured voice. Imported only when a real build voices.

    :param record: Voice record from the registry.
    :returns: A synthesizer ``build_reviews`` can call.
    """
    from synthesize_beat import synthesize_line

    def speak(text: str, wav_path: Path) -> None:
        synthesize_line(text, record, wav_path)

    return speak


def _scorers() -> tuple[
    Callable[[Path], Transcript],
    Callable[[Path, float, float], tuple[str, ...]] | None,
]:
    """Return Whisper and phoneme callbacks, or empty fallbacks.

    :returns: ``transcribe`` and optional ``decode``.
    """
    hint = (
        "uv run --with openai-whisper --with transformers --with torch. "
        "Do not pip install them globally."
    )

    def transcribe(path: Path) -> Transcript:
        try:
            from pronunciation_qa import transcribe_take

            return transcribe_take(path)
        except PronunciationQAError as exc:
            logger.warning("{}\nHint: {}", exc, hint)
            return Transcript(text="", words=())

    def decode(path: Path, start: float, end: float) -> tuple[str, ...]:
        try:
            from pronunciation_qa import decode_span_phones

            return decode_span_phones(path, start, end)
        except PronunciationQAError as exc:
            logger.warning("{}\nHint: {}", exc, hint)
            return ()

    return transcribe, decode


@app.command()
def build(
    project: Path = typer.Argument(..., help="Project directory with script.md."),
    voice: str | None = typer.Option(
        None, "--voice", help="Override the script voice."
    ),
    lexicon: Path = typer.Option(
        DEFAULT_LEXICON, "--lexicon", help="Lexicon JSON."
    ),
    no_voice: bool = typer.Option(
        False, "--no-voice", help="Write the page without synthesizing."
    ),
    also: list[str] = typer.Option(
        [], "--also", help="Queue an extra spoken word."
    ),
    voices: Path = typer.Option(
        DEFAULT_VOICES, "--voices", help="Voice registry."
    ),
) -> None:
    """Scan the script and write a listening page."""
    script_path = project / "script.md"
    if not script_path.is_file():
        logger.error("Error: script not found: {}", script_path)
        raise typer.Exit(code=2)
    try:
        parsed = parse_script(script_path.read_text(encoding="utf-8"))
        words = load_lexicon(lexicon)
    except (ScriptError, LexiconError) as exc:
        logger.error("Error: {}", exc)
        raise typer.Exit(code=2) from exc
    voice_id = voice or parsed.voice
    common = load_common_words(DEFAULT_COMMON)
    terms = scan_terms(parsed, words, common, also=tuple(also))
    review_dir = _review_dir(project)
    review_dir.mkdir(parents=True, exist_ok=True)
    previous = ()
    manifest_path = review_dir / "manifest.json"
    if manifest_path.is_file():
        try:
            previous = load_manifest(manifest_path)
        except LexiconError as exc:
            logger.warning("Ignoring unreadable manifest: {}", exc)
    redos = _redos(review_dir)
    if no_voice:
        reviews = silent_reviews(
            terms,
            lexicon=words,
            voice_id=voice_id,
            phonemize=espeak_ipa,
            redos=redos,
        )
    else:
        try:
            record = get_voice(load_registry(voices), voice_id)
        except VoiceError as exc:
            logger.error("Error: {}", exc)
            raise typer.Exit(code=2) from exc
        transcribe, decode = _scorers()
        reviews = build_reviews(
            terms,
            lexicon=words,
            voice_id=voice_id,
            out_dir=review_dir,
            phonemize=espeak_ipa,
            synthesize=_speak_with(record),
            transcribe=transcribe,
            decode=decode,
            previous=previous,
            redos=redos,
        )
    dump_manifest(reviews, voice_id, review_dir / "manifest.json")
    (review_dir / "index.html").write_text(
        render_page(reviews, voice_id), encoding="utf-8"
    )
    logger.info("Wrote {}", review_dir / "index.html")


@app.command()
def serve(
    project: Path = typer.Argument(..., help="Project directory with a review."),
    host: str = typer.Option("auto", "--host", help="Bind address, or auto."),
    port: int = typer.Option(DEFAULT_PORT, "--port", help="Bind port."),
) -> None:
    """Serve the listening page on the Tailscale address when possible."""
    review_dir = _review_dir(project)
    if not (review_dir / "index.html").is_file():
        logger.error("Error: review page not found: {}", review_dir / "index.html")
        raise typer.Exit(code=2)
    bound = listen_host(host)
    server = serve_review(review_dir, bound, port)
    url = f"http://{bound}:{server.server_address[1]}/"
    if bound == "127.0.0.1":
        logger.info(
            "Listening on {}. This address is only this machine. "
            "Pass --host with the Tailscale IP when a phone should open the page.",
            url,
        )
    else:
        logger.info(
            "Listening on {}. Open that on a phone or a Mac that is on the tailnet.",
            url,
        )
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        server.shutdown()
        server.server_close()


@app.command("merge")
def merge_command(
    project: Path = typer.Argument(..., help="Project directory with decisions."),
    lexicon: Path = typer.Option(
        DEFAULT_LEXICON, "--lexicon", help="Lexicon JSON."
    ),
) -> None:
    """Write tapped readings into the skill lexicon."""
    review_dir = _review_dir(project)
    decisions_path = review_dir / "decisions.json"
    if not decisions_path.is_file():
        logger.error("Error: decisions file missing: {}", decisions_path)
        raise typer.Exit(code=2)
    try:
        current = load_lexicon(lexicon)
        reviews = load_manifest(review_dir / "manifest.json")
        decisions = load_decisions(decisions_path)
        revised, messages = merge_decisions(
            current,
            decisions,
            reviews,
            updated=date.today().isoformat(),
            phonemize=espeak_ipa,
            arpabet=lambda _text: "",
        )
    except LexiconError as exc:
        logger.error("Error: {}", exc)
        raise typer.Exit(code=2) from exc
    for message in messages:
        logger.info(message)
    if revised.version != current.version:
        dump_lexicon(revised, lexicon)
        logger.info("Wrote lexicon version {}", revised.version)


if __name__ == "__main__":
    app()
