"""Marketing analysis via LLM.

The analyzer supports two providers: OpenAI (GPT-4o with vision) and Anthropic (Claude 3.5
Sonnet with vision). Both receive the same structured prompt and return a strict JSON object
matching ``AnalysisReport``.
"""

from __future__ import annotations

import base64
import json
from pathlib import Path

from .config import Config
from .models import AnalysisReport, FrameDescription, ReelMetadata, Transcript


class AnalysisError(RuntimeError):
    pass


SYSTEM_PROMPT = """You are a senior short-form video marketing strategist.
You review Instagram Reels, TikTok, Facebook Reels, and YouTube Shorts, and you produce rigorous,
specific marketing analyses aimed at helping a creator reproduce what works and improve on it.

You MUST respond with a single JSON object and no prose around it. Use this schema exactly:

{
  "summary": "2-4 sentence plain-language summary of the video and why it works",
  "hook": {
    "text": "verbatim opening line or visual hook description",
    "timing_seconds": 0.0,
    "why_it_works": "concrete mechanism (curiosity gap, pattern interrupt, contradiction, etc.)",
    "score_0_10": 8
  },
  "retention": {
    "pacing": "description of cuts-per-second, rhythm, silence usage",
    "pattern_interrupts": ["list of specific moments that re-engage attention"],
    "editing_techniques": ["jump cuts", "zoom-ins", "on-screen text callouts", ...],
    "weak_points": ["where viewers are likely to drop off and why"]
  },
  "strategy": {
    "target_audience": "who this is designed for",
    "value_proposition": "what the viewer gets",
    "emotional_triggers": ["curiosity", "FOMO", "aspiration", ...],
    "cta": "explicit or implicit call to action"
  },
  "hashtag_strategy": {
    "observed_hashtags": ["..."],
    "assessment": "are they niche/broad/irrelevant; what to change"
  },
  "formula": "A reproducible template the creator can follow, written as a shot-by-shot script skeleton with timing guidance",
  "improvements": [
    "Specific, actionable suggestions to make the video convert/retain better"
  ],
  "alternative_hooks": [
    "3-5 alternative opening lines the creator could A/B test, each <= 12 words"
  ],
  "comment_intelligence": {
    "sentiment": "overall sentiment of the comments (positive / mixed / negative) with 1 sentence of evidence",
    "audience_voice": "what the comments reveal about who is actually watching and what they care about",
    "recurring_questions": ["questions viewers keep asking — each is a direct content-idea for a follow-up"],
    "objections": ["objections, doubts, or pushback that came up in the comments"],
    "content_ideas": ["2-4 concrete follow-up video ideas derived from the comment section"]
  },
  "risks": [
    "Potential platform or audience risks (ban-worthy content, misleading claims, etc.) — empty list if none"
  ]
}

If the comments section is empty, set "comment_intelligence" to null rather than inventing data.

Ground every claim in evidence from the frames, top comments, and metadata that you were given.
Transcription of the audio is optional — when it is missing, rely on what is visible in the
frames and what viewers say in the comments. Never invent metrics. If information is missing,
say so in that field rather than guessing. Write the analysis in the dominant language of the
caption / comments (e.g. Russian comments => Russian analysis), falling back to English.
"""


def _encode_image(path: str | Path) -> str:
    return base64.standard_b64encode(Path(path).read_bytes()).decode("ascii")


def _build_user_payload(
    metadata: ReelMetadata,
    transcript: Transcript,
    frames: list[FrameDescription],
) -> str:
    meta_dict = metadata.model_dump()
    meta_dict["engagement_rate"] = metadata.engagement_rate
    parts = [
        "# Reel context",
        "```json",
        json.dumps(meta_dict, ensure_ascii=False, indent=2, default=str),
        "```",
    ]
    has_transcript = bool(transcript.text) or bool(transcript.segments)
    if has_transcript:
        parts.extend(
            [
                "",
                "# Transcript",
                f"Language: {transcript.language or 'unknown'}",
                "",
                "## Segments (start_s - end_s: text)",
            ]
        )
        if transcript.segments:
            parts.extend(
                f"{seg.start:.2f} - {seg.end:.2f}: {seg.text}" for seg in transcript.segments
            )
        else:
            parts.append("(segments not available)")
        parts.extend(["", "## Full text", transcript.text or "(empty)"])
    else:
        parts.extend(
            [
                "",
                "# Transcript",
                "(transcription disabled — analyse the video using the frames, caption, and comments only)",
            ]
        )

    if metadata.top_comments:
        parts.extend(
            [
                "",
                "# Top comments (most-liked first)",
                "Use these as evidence for the comment_intelligence section — they are the audience's own words.",
            ]
        )
        for idx, c in enumerate(metadata.top_comments, start=1):
            likes = c.like_count if c.like_count is not None else "?"
            author = c.author or "anon"
            text = c.text.replace("\n", " ").strip()
            parts.append(f"{idx:>2}. [@{author} · {likes} likes] {text}")

    if metadata.reactions and metadata.reactions.total:
        parts.extend(
            [
                "",
                "# Facebook reactions breakdown",
                f"Total: {metadata.reactions.total}",
            ]
        )
        parts.extend(
            f"- {k}: {v}"
            for k, v in metadata.reactions.model_dump().items()
            if isinstance(v, int)
        )

    if frames:
        parts.extend(
            [
                "",
                "# Frames",
                "Key frames were sampled at the timestamps listed below. Treat them as visual evidence.",
            ]
        )
        parts.extend(f"- t={f.timestamp:.2f}s -> {f.path}" for f in frames)
    parts.extend(
        [
            "",
            "Produce the JSON analysis now. Remember: raw JSON, no markdown fences, no preface.",
        ]
    )
    return "\n".join(parts)


def _extract_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        # Strip ```json ... ``` fences if the model ignored instructions.
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
        text = text.strip()
    # Find the outermost JSON object.
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise AnalysisError(f"LLM response did not contain JSON object: {text[:200]}")
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise AnalysisError(f"Failed to parse LLM JSON: {exc}. Raw: {text[:400]}") from exc


def analyze_openai(
    metadata: ReelMetadata,
    transcript: Transcript,
    frames: list[FrameDescription],
    config: Config,
) -> AnalysisReport:
    if not config.has_openai:
        raise AnalysisError("OPENAI_API_KEY not set")
    from openai import OpenAI

    client = OpenAI(api_key=config.openai_api_key)
    user_text = _build_user_payload(metadata, transcript, frames)

    content: list[dict] = [{"type": "text", "text": user_text}]
    for frame in frames:
        data = _encode_image(frame.path)
        content.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{data}", "detail": "low"},
            }
        )

    response = client.chat.completions.create(
        model=config.openai_model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": content},
        ],
        response_format={"type": "json_object"},
        temperature=0.4,
    )
    raw = response.choices[0].message.content or ""
    data = _extract_json(raw)
    return _coerce_report(data)


def analyze_anthropic(
    metadata: ReelMetadata,
    transcript: Transcript,
    frames: list[FrameDescription],
    config: Config,
) -> AnalysisReport:
    if not config.has_anthropic:
        raise AnalysisError("ANTHROPIC_API_KEY not set")
    import anthropic

    client = anthropic.Anthropic(api_key=config.anthropic_api_key)
    user_text = _build_user_payload(metadata, transcript, frames)

    content_blocks: list[dict] = []
    for frame in frames:
        content_blocks.append(
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": "image/jpeg",
                    "data": _encode_image(frame.path),
                },
            }
        )
    content_blocks.append({"type": "text", "text": user_text})

    message = client.messages.create(
        model=config.anthropic_model,
        max_tokens=2500,
        temperature=0.4,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": content_blocks}],
    )
    raw = "".join(block.text for block in message.content if getattr(block, "type", None) == "text")
    data = _extract_json(raw)
    return _coerce_report(data)


def _coerce_report(data: dict) -> AnalysisReport:
    try:
        return AnalysisReport(
            summary=data.get("summary", ""),
            hook=data.get("hook", {}) or {},
            retention=data.get("retention", {}) or {},
            strategy=data.get("strategy", {}) or {},
            hashtag_strategy=data.get("hashtag_strategy") or None,
            formula=data.get("formula", ""),
            improvements=list(data.get("improvements") or []),
            alternative_hooks=list(data.get("alternative_hooks") or []),
            comment_intelligence=data.get("comment_intelligence") or None,
            risks=list(data.get("risks") or []),
            raw_json=data,
        )
    except Exception as exc:  # noqa: BLE001
        raise AnalysisError(f"Could not build AnalysisReport from LLM output: {exc}") from exc


def analyze(
    metadata: ReelMetadata,
    transcript: Transcript,
    frames: list[FrameDescription],
    config: Config,
) -> AnalysisReport:
    provider = config.llm_provider
    if provider == "openai":
        return analyze_openai(metadata, transcript, frames, config)
    if provider == "anthropic":
        return analyze_anthropic(metadata, transcript, frames, config)
    raise AnalysisError(f"Unknown LLM_PROVIDER={provider!r}")
