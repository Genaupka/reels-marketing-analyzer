"""Tests for analyzer helpers (pure functions, no network)."""

from __future__ import annotations

import pytest

from reels_analyzer.analyzer import AnalysisError, _build_user_payload, _coerce_report, _extract_json
from reels_analyzer.models import Comment, ReelMetadata, Transcript, TranscriptSegment


def test_extract_json_plain():
    raw = '{"summary": "hi", "hook": {}}'
    assert _extract_json(raw) == {"summary": "hi", "hook": {}}


def test_extract_json_with_fences():
    raw = '```json\n{"summary": "hi"}\n```'
    assert _extract_json(raw) == {"summary": "hi"}


def test_extract_json_with_prose():
    raw = 'Sure, here is the analysis:\n{"summary": "hi"}\nThanks!'
    assert _extract_json(raw) == {"summary": "hi"}


def test_extract_json_invalid():
    with pytest.raises(AnalysisError):
        _extract_json("no json here")


def test_coerce_report_fills_defaults():
    report = _coerce_report({"summary": "ok"})
    assert report.summary == "ok"
    assert report.improvements == []
    assert report.alternative_hooks == []
    assert report.risks == []
    assert report.hook == {}
    assert report.comment_intelligence is None


def test_coerce_report_keeps_comment_intelligence():
    report = _coerce_report(
        {
            "summary": "ok",
            "comment_intelligence": {"sentiment": "positive", "audience_voice": "buyers"},
        }
    )
    assert report.comment_intelligence == {"sentiment": "positive", "audience_voice": "buyers"}


def _base_metadata(**overrides) -> ReelMetadata:
    base = ReelMetadata(platform="facebook", source_url="https://www.facebook.com/reel/1/")
    for k, v in overrides.items():
        setattr(base, k, v)
    return base


def test_build_user_payload_without_transcript_states_so():
    payload = _build_user_payload(_base_metadata(), Transcript(text="", segments=[]), [])
    assert "transcription disabled" in payload
    assert "## Full text" not in payload
    assert "# Top comments" not in payload  # no comments provided


def test_build_user_payload_includes_comments_and_reactions():
    metadata = _base_metadata(
        top_comments=[
            Comment(text="great post", author="a", like_count=40),
            Comment(text="where to buy?", author="b", like_count=10),
        ],
    )
    payload = _build_user_payload(metadata, Transcript(text="", segments=[]), [])
    assert "# Top comments" in payload
    assert "great post" in payload
    assert "where to buy?" in payload


def test_build_user_payload_renders_transcript_when_present():
    tr = Transcript(
        language="en",
        text="hello world",
        segments=[TranscriptSegment(start=0.0, end=1.0, text="hello world")],
    )
    payload = _build_user_payload(_base_metadata(), tr, [])
    assert "hello world" in payload
    assert "transcription disabled" not in payload
