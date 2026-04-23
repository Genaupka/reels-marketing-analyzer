"""Render the final Markdown report."""

from __future__ import annotations

import json
from pathlib import Path
from textwrap import dedent

from .models import AnalysisReport, FrameDescription, ReelMetadata, Transcript


def _fmt_number(value: int | float | None) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:,.2f}"
    return f"{value:,}"


def _fmt_engagement(metadata: ReelMetadata) -> str:
    rate = metadata.engagement_rate
    if rate is None:
        return "—"
    return f"{rate * 100:.2f}% (likes/views)"


def _bullet(items: list[str]) -> str:
    if not items:
        return "- —"
    return "\n".join(f"- {item}" for item in items)


def render_markdown(
    metadata: ReelMetadata,
    transcript: Transcript,
    frames: list[FrameDescription],
    analysis: AnalysisReport,
) -> str:
    hook = analysis.hook or {}
    retention = analysis.retention or {}
    strategy = analysis.strategy or {}
    hashtag_strategy = analysis.hashtag_strategy or {}

    header = dedent(
        f"""
        # Marketing Analysis — {metadata.platform.title()} Reel

        - **Source**: {metadata.source_url}
        - **Author**: {metadata.author or '—'}
        - **Posted**: {metadata.posted_at or '—'}
        - **Duration**: {_fmt_number(metadata.duration_seconds)} s
        - **Views**: {_fmt_number(metadata.view_count)}  |  **Likes**: {_fmt_number(metadata.like_count)}  |  **Comments**: {_fmt_number(metadata.comment_count)}  |  **Shares**: {_fmt_number(metadata.share_count)}
        - **Engagement rate**: {_fmt_engagement(metadata)}
        - **Music**: {metadata.music_title or '—'} — {metadata.music_author or '—'}
        """
    ).strip()

    caption_block = dedent(
        f"""
        ## Caption
        ```
        {metadata.caption or '(no caption)'}
        ```
        Hashtags: {', '.join('#' + h for h in metadata.hashtags) or '—'}
        Mentions: {', '.join('@' + m for m in metadata.mentions) or '—'}
        """
    ).strip()

    summary_block = f"## Summary\n\n{analysis.summary or '—'}"

    hook_block = dedent(
        f"""
        ## Hook
        - **Text / visual**: {hook.get('text', '—')}
        - **Timing**: {hook.get('timing_seconds', '—')} s
        - **Why it works**: {hook.get('why_it_works', '—')}
        - **Score**: {hook.get('score_0_10', '—')}/10
        """
    ).strip()

    retention_block = dedent(
        f"""
        ## Retention mechanics
        - **Pacing**: {retention.get('pacing', '—')}
        - **Pattern interrupts**:
        {_bullet(list(retention.get('pattern_interrupts') or []))}
        - **Editing techniques**:
        {_bullet(list(retention.get('editing_techniques') or []))}
        - **Weak points**:
        {_bullet(list(retention.get('weak_points') or []))}
        """
    ).strip()

    strategy_block = dedent(
        f"""
        ## Strategy
        - **Target audience**: {strategy.get('target_audience', '—')}
        - **Value proposition**: {strategy.get('value_proposition', '—')}
        - **Emotional triggers**:
        {_bullet(list(strategy.get('emotional_triggers') or []))}
        - **Call to action**: {strategy.get('cta', '—')}
        """
    ).strip()

    hashtag_block = dedent(
        f"""
        ## Hashtag strategy
        - **Observed**: {', '.join('#' + h for h in (hashtag_strategy.get('observed_hashtags') or [])) or '—'}
        - **Assessment**: {hashtag_strategy.get('assessment', '—')}
        """
    ).strip()

    formula_block = f"## Reusable formula\n\n{analysis.formula or '—'}"

    improvements_block = "## Improvements\n\n" + _bullet(analysis.improvements)
    alt_hooks_block = "## Alternative hooks to A/B test\n\n" + _bullet(analysis.alternative_hooks)
    risks_block = "## Risks\n\n" + _bullet(analysis.risks)

    ci = analysis.comment_intelligence or {}
    comment_intel_lines = ["## Comment intelligence"]
    if ci:
        comment_intel_lines.extend(
            [
                f"- **Sentiment**: {ci.get('sentiment', '—')}",
                f"- **Audience voice**: {ci.get('audience_voice', '—')}",
                "- **Recurring questions**:",
                _bullet(list(ci.get("recurring_questions") or [])),
                "- **Objections**:",
                _bullet(list(ci.get("objections") or [])),
                "- **Content ideas**:",
                _bullet(list(ci.get("content_ideas") or [])),
            ]
        )
    else:
        comment_intel_lines.append("_(not enough comments to analyse)_")
    comment_intel_block = "\n".join(comment_intel_lines)

    if metadata.top_comments:
        top_comments_lines = ["## Top comments (evidence)"]
        top_comments_lines.append("| # | Likes | Author | Comment |")
        top_comments_lines.append("|--:|------:|:-------|:--------|")
        for idx, c in enumerate(metadata.top_comments, start=1):
            text = c.text.replace("|", "\\|").replace("\n", " ")
            if len(text) > 300:
                text = text[:297] + "…"
            likes = c.like_count if c.like_count is not None else "—"
            author = c.author or "anon"
            top_comments_lines.append(f"| {idx} | {likes} | @{author} | {text} |")
        top_comments_block = "\n".join(top_comments_lines)
    else:
        top_comments_block = ""

    if metadata.reactions and metadata.reactions.total:
        rd = metadata.reactions.model_dump()
        reactions_lines = ["## Facebook reactions breakdown", f"Total: **{metadata.reactions.total}**", ""]
        reactions_lines.append("| Reaction | Count |")
        reactions_lines.append("|:---------|------:|")
        for name, count in rd.items():
            if isinstance(count, int):
                reactions_lines.append(f"| {name} | {count:,} |")
        reactions_block = "\n".join(reactions_lines)
    else:
        reactions_block = ""

    has_transcript = bool(transcript.text) or bool(transcript.segments)
    if has_transcript:
        transcript_block_lines = [
            "## Transcript",
            f"Language: `{transcript.language or 'unknown'}`",
            "",
        ]
        if transcript.segments:
            transcript_block_lines.append("| Start | End | Text |")
            transcript_block_lines.append("|------:|----:|:-----|")
            for seg in transcript.segments:
                text = seg.text.replace("|", "\\|")
                transcript_block_lines.append(f"| {seg.start:.2f} | {seg.end:.2f} | {text} |")
        else:
            transcript_block_lines.append(transcript.text or "_(no speech detected)_")
        transcript_block = "\n".join(transcript_block_lines)
    else:
        transcript_block = ""

    frames_block_lines = ["## Sampled frames"]
    if frames:
        for f in frames:
            rel = Path(f.path).name
            frames_block_lines.append(f"- `t={f.timestamp:.2f}s` — `{rel}`")
    else:
        frames_block_lines.append("_(no frames extracted)_")
    frames_block = "\n".join(frames_block_lines)

    sections = [
        header,
        caption_block,
        summary_block,
        hook_block,
        retention_block,
        strategy_block,
        hashtag_block,
        formula_block,
        improvements_block,
        alt_hooks_block,
        comment_intel_block,
    ]
    if top_comments_block:
        sections.append(top_comments_block)
    if reactions_block:
        sections.append(reactions_block)
    sections.append(risks_block)
    if transcript_block:
        sections.append(transcript_block)
    sections.extend([frames_block, "---", "_Generated by reels-marketing-analyzer._"])
    return "\n\n".join(sections)


def write_report(
    out_dir: Path,
    metadata: ReelMetadata,
    transcript: Transcript,
    frames: list[FrameDescription],
    analysis: AnalysisReport,
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    markdown = render_markdown(metadata, transcript, frames, analysis)
    report_path = out_dir / "analysis.md"
    report_path.write_text(markdown, encoding="utf-8")

    (out_dir / "metadata.json").write_text(
        json.dumps(metadata.model_dump(), ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    (out_dir / "transcript.json").write_text(
        json.dumps(transcript.model_dump(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    if analysis.raw_json is not None:
        (out_dir / "analysis.json").write_text(
            json.dumps(analysis.raw_json, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    return report_path
