"""Tests for analyzer helpers (pure functions, no network)."""

from __future__ import annotations

import pytest

from reels_analyzer.analyzer import AnalysisError, _coerce_report, _extract_json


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
