"""Tests for Markdown report rendering."""

from __future__ import annotations

from reels_analyzer.models import (
    AnalysisReport,
    Comment,
    ReactionBreakdown,
    ReelMetadata,
    Transcript,
    TranscriptSegment,
)
from reels_analyzer.report import render_markdown


def _minimal_analysis(**overrides) -> AnalysisReport:
    base = AnalysisReport(
        summary="Short hook test",
        hook={"text": "look at this", "timing_seconds": 0.5, "why_it_works": "curiosity", "score_0_10": 8},
        retention={"pacing": "fast", "pattern_interrupts": ["zoom"], "editing_techniques": ["jump cut"]},
        strategy={"target_audience": "marketers", "value_proposition": "tips", "emotional_triggers": ["curiosity"]},
        formula="do X then Y",
        improvements=["tighten first 3s"],
        alternative_hooks=["A", "B"],
    )
    for k, v in overrides.items():
        setattr(base, k, v)
    return base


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
    analysis = _minimal_analysis()

    md = render_markdown(metadata, transcript, [], analysis)
    assert "# Marketing Analysis" in md
    assert "## Hook" in md
    assert "## Retention mechanics" in md
    assert "## Strategy" in md
    assert "## Reusable formula" in md
    assert "## Improvements" in md
    assert "## Alternative hooks to A/B test" in md
    assert "## Comment intelligence" in md
    assert "hello world" in md
    assert "10.00%" in md  # 100/1000 engagement rate


def test_render_markdown_with_comments_and_reactions():
    metadata = ReelMetadata(
        platform="facebook",
        source_url="https://www.facebook.com/reel/X",
        author="page",
        duration_seconds=30.0,
        view_count=10_000,
        like_count=500,
        comment_count=2,
        reactions=ReactionBreakdown(like=400, love=80, haha=20),
        top_comments=[
            Comment(author="alice", text="Love this!", like_count=50),
            Comment(author="bob", text="Where is link?", like_count=30),
        ],
    )
    transcript = Transcript(language="en", text="")
    analysis = _minimal_analysis(
        comment_intelligence={
            "sentiment": "positive",
            "audience_voice": "curious buyers",
            "recurring_questions": ["where is link"],
            "objections": [],
            "content_ideas": ["how to buy"],
        }
    )

    md = render_markdown(metadata, transcript, [], analysis)
    assert "## Top comments (evidence)" in md
    assert "Love this!" in md
    assert "Where is link?" in md
    assert "## Facebook reactions breakdown" in md
    assert "| like | 400 |" in md
    assert "audience_voice" not in md  # key name must not leak — we render it as label
    assert "curious buyers" in md
    assert "where is link" in md


def test_render_markdown_without_comments_states_so():
    metadata = ReelMetadata(
        platform="instagram",
        source_url="https://www.instagram.com/reel/X/",
    )
    transcript = Transcript(language="en", text="")
    analysis = _minimal_analysis(comment_intelligence=None)
    md = render_markdown(metadata, transcript, [], analysis)
    assert "## Comment intelligence" in md
    assert "not enough comments to analyse" in md
    assert "## Top comments (evidence)" not in md
    assert "## Facebook reactions breakdown" not in md


def test_render_markdown_omits_transcript_section_when_empty():
    metadata = ReelMetadata(platform="facebook", source_url="https://www.facebook.com/reel/X/")
    transcript = Transcript(text="", segments=[])
    analysis = _minimal_analysis()
    md = render_markdown(metadata, transcript, [], analysis)
    assert "## Transcript" not in md


def test_render_markdown_includes_transcript_section_when_present():
    metadata = ReelMetadata(platform="facebook", source_url="https://www.facebook.com/reel/X/")
    transcript = Transcript(
        language="en",
        text="hello",
        segments=[TranscriptSegment(start=0.0, end=0.5, text="hello")],
    )
    analysis = _minimal_analysis()
    md = render_markdown(metadata, transcript, [], analysis)
    assert "## Transcript" in md
    assert "hello" in md
