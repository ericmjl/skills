"""Page and server tests. They bind localhost and do not load a voice model."""

from __future__ import annotations

import json
from pathlib import Path

from lexicon_candidates import ScoredCandidate, TakeScore, TermReview, dump_manifest
from lexicon_review import app, listen_host, render_page, serve_review
from typer.testing import CliRunner

SKILL = Path(__file__).resolve().parents[1]


def _review() -> TermReview:
    isolated = TakeScore(
        "isolated",
        "muh ree moh",
        "terms/marimo/isolated-abc.wav",
        0.9,
        True,
        "muh ree moh",
    )
    carrier = TakeScore(
        "carrier",
        "So muh ree moh keeps it.",
        "terms/marimo/carrier-def.wav",
        0.8,
        False,
        "So muh ree moh keeps it.",
    )
    return TermReview(
        term="marimo",
        reason="uncommon",
        context="So marimo keeps it.",
        beat_index=2,
        reference_ipa="m ə r i m oʊ",
        voice_id="eric",
        candidates=(ScoredCandidate("muh ree moh", "espeak", 1, (isolated, carrier)),),
    )


def test_page_shows_the_word_the_sentence_and_both_clips() -> None:
    """Eric can see the script sentence and play the isolated and carrier takes."""
    html = render_page((_review(),), "eric")
    assert "marimo" in html
    assert "So marimo keeps it." in html
    assert "muh ree moh" in html
    assert 'src="terms/marimo/isolated-abc.wav"' in html
    assert 'src="terms/marimo/carrier-def.wav"' in html
    assert "None of these" in html
    assert " checked" not in html
    assert 'checked="' not in html


def test_listen_host_keeps_an_explicit_address(monkeypatch) -> None:
    """An explicit host is not replaced with a Tailscale lookup."""

    def explode(*_args, **_kwargs):
        raise AssertionError("tailscale should not run")

    monkeypatch.setattr("lexicon_review.subprocess.run", explode)
    assert listen_host("127.0.0.1") == "127.0.0.1"


def test_server_saves_a_decision_and_rejects_an_unheard_respelling(
    tmp_path: Path,
) -> None:
    """POST /decisions writes the file. A respelling that was not voiced does not."""
    review_dir = tmp_path / "audio" / "lexicon-review"
    review_dir.mkdir(parents=True)
    (review_dir / "index.html").write_text(
        render_page((_review(),), "eric"), encoding="utf-8"
    )
    dump_manifest((_review(),), "eric", review_dir / "manifest.json")
    server = serve_review(review_dir, "127.0.0.1", 0)
    try:
        import urllib.error
        import urllib.request

        url = f"http://127.0.0.1:{server.server_address[1]}/decisions"
        body = json.dumps(
            {
                "version": 1,
                "voice": "eric",
                "decisions": [
                    {
                        "term": "marimo",
                        "choice": "candidate",
                        "respelling": "muh ree moh",
                        "source": "espeak",
                    }
                ],
            }
        ).encode()
        request = urllib.request.Request(url, data=body, method="POST")
        with urllib.request.urlopen(request) as response:
            assert response.status == 204
        saved = json.loads((review_dir / "decisions.json").read_text(encoding="utf-8"))
        assert saved["decisions"][0]["respelling"] == "muh ree moh"
        bad = json.dumps(
            {
                "version": 1,
                "voice": "eric",
                "decisions": [
                    {
                        "term": "marimo",
                        "choice": "candidate",
                        "respelling": "not voiced",
                        "source": "espeak",
                    }
                ],
            }
        ).encode()
        rejected = urllib.request.Request(url, data=bad, method="POST")
        try:
            urllib.request.urlopen(rejected)
        except urllib.error.HTTPError as exc:
            assert exc.code == 400
        else:
            raise AssertionError("unheard respelling was accepted")
    finally:
        server.shutdown()
        server.server_close()


def test_build_no_voice_writes_a_page_without_importing_tts(tmp_path: Path) -> None:
    """--no-voice writes the review and does not load synthesize_beat."""
    project = tmp_path / "proj"
    project.mkdir()
    (project / "script.md").write_text(
        """# Artifact

A notebook

# Voice

eric

# Beats

## Beat 0

- join: none
- spoken: So marimo keeps the notebook alive today.
- visual: A notebook.
- number: none
- source: none
- delta: none
""",
        encoding="utf-8",
    )
    result = CliRunner().invoke(
        app,
        ["build", str(project), "--no-voice", "--also", "alive"],
    )
    assert result.exit_code == 0, result.output
    page = (project / "audio" / "lexicon-review" / "index.html").read_text(
        encoding="utf-8"
    )
    assert "marimo" in page
    manifest = json.loads(
        (project / "audio" / "lexicon-review" / "manifest.json").read_text(
            encoding="utf-8"
        )
    )
    terms = [item["term"] for item in manifest["terms"]]
    assert "marimo" in terms
    assert "alive" in terms
    wavs = list((project / "audio" / "lexicon-review").rglob("*.wav"))
    assert wavs == []
