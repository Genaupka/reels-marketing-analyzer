"""Tests for Markdown report rendering."""

from __future__ import annotations

from reels_analyzer.models import AnalysisReport, ReelMetadata, Transcript, TranscriptSegment
from reels_analyzer.report import render_markdown


def test_render_markdown_contains_sections():
    metadata = ReelMetadata(
        platform="instagram",
        source_url="https://www.instagram.com/reel/X/",
        author="demo",
        caption="Hello #world",
        hashtags=["world"],
        duration_seconds=12.5,
        view_count=1000,
        like_count=100,
        comment_count=5,
    )
    transcript = Transcript(
        language="en",
        text="hello world",
        segments=[TranscriptSegment(start=0.0, end=1.0, text="hello world")],
    )
    analysis = AnalysisReport(
        summary="Short hook test",
        hook={"text": "look at this", "timing_seconds": 0.5, "why_it_works": "curiosity", "score_0_10": 8},
        retention={"pacing": "fast", "pattern_interrupts": ["zoom"], "editing_techniques": ["jump cut"]},
        strategy={"target_audience": "marketers", "value_proposition": "tips", "emotional_triggers": ["curiosity"]},
        formula="do X then Y",
        improvements=["tighten first 3s"],
        alternative_hooks=["A", "B"],
    )

    md = render_markdown(metadata, transcript, [], analysis)
    assert "# Marketing Analysis" in md
    assert "## Hook" in md
    assert "## Retention mechanics" in md
    assert "## Strategy" in md
    assert "## Reusable formula" in md
    assert "## Improvements" in md
    assert "## Alternative hooks to A/B test" in md
    assert "hello world" in md
    assert "10.00%" in md  # 100/1000 engagement rate
