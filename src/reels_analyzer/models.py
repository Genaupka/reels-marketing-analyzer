"""Typed data models used across the pipeline."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ReactionBreakdown(BaseModel):
    """Facebook reactions split-out (like / love / haha / wow / sad / angry / care)."""

    like: int | None = None
    love: int | None = None
    haha: int | None = None
    wow: int | None = None
    sad: int | None = None
    angry: int | None = None
    care: int | None = None

    @property
    def total(self) -> int | None:
        values = [v for v in self.model_dump().values() if isinstance(v, int)]
        return sum(values) if values else None


class Comment(BaseModel):
    author: str | None = None
    text: str
    like_count: int | None = None
    reply_count: int | None = None
    posted_at: str | None = None


class ReelMetadata(BaseModel):
    """Metadata about the source reel/short."""

    platform: str
    source_url: str
    shortcode: str | None = None
    author: str | None = None
    author_url: str | None = None
    caption: str | None = None
    hashtags: list[str] = Field(default_factory=list)
    mentions: list[str] = Field(default_factory=list)
    duration_seconds: float | None = None
    view_count: int | None = None
    like_count: int | None = None
    comment_count: int | None = None
    share_count: int | None = None
    reactions: ReactionBreakdown | None = None
    top_comments: list[Comment] = Field(default_factory=list)
    music_title: str | None = None
    music_author: str | None = None
    posted_at: str | None = None  # ISO-8601 if known
    thumbnail_url: str | None = None
    extra: dict = Field(default_factory=dict)

    @property
    def engagement_rate(self) -> float | None:
        """Likes / views if both are known."""
        if self.view_count and self.like_count is not None and self.view_count > 0:
            return round(self.like_count / self.view_count, 4)
        return None


class TranscriptSegment(BaseModel):
    start: float
    end: float
    text: str


class Transcript(BaseModel):
    language: str | None = None
    text: str
    segments: list[TranscriptSegment] = Field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        return not self.text.strip()


class FrameDescription(BaseModel):
    timestamp: float
    path: str
    description: str | None = None


class AnalysisReport(BaseModel):
    """Structured output produced by the marketing-analysis LLM pass."""

    summary: str
    hook: dict  # {text, timing_seconds, why_it_works, score_0_10}
    retention: dict  # {pacing, pattern_interrupts, editing_techniques, weak_points}
    strategy: dict  # {target_audience, value_proposition, emotional_triggers, cta}
    hashtag_strategy: dict | None = None
    formula: str  # reproducible template/scenario
    improvements: list[str]
    alternative_hooks: list[str]
    comment_intelligence: dict | None = None
    risks: list[str] = Field(default_factory=list)
    raw_json: dict | None = None


class PipelineResult(BaseModel):
    metadata: ReelMetadata
    video_path: str
    transcript: Transcript
    frames: list[FrameDescription] = Field(default_factory=list)
    analysis: AnalysisReport
    report_markdown_path: str
