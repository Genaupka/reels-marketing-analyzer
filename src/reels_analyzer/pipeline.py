"""End-to-end pipeline orchestration."""

from __future__ import annotations

from pathlib import Path

from slugify import slugify

from .analyzer import analyze
from .config import Config
from .downloader import detect_platform, download_reel
from .frames import extract_key_frames
from .models import PipelineResult, Transcript
from .report import write_report
from .transcriber import transcribe


def _pick_output_dir(root: Path, url: str) -> Path:
    slug = slugify(url, max_length=80)
    platform = detect_platform(url)
    target = root / platform / slug
    target.mkdir(parents=True, exist_ok=True)
    return target


def run_pipeline(
    url: str,
    config: Config,
    *,
    prefer_apify: bool = False,
    skip_transcription: bool = False,
    skip_frames: bool = False,
    max_frames: int = 8,
    output_root: Path | None = None,
) -> PipelineResult:
    root = output_root or config.output_root
    out_dir = _pick_output_dir(Path(root), url)

    video_path, metadata = download_reel(url, out_dir, config, prefer_apify=prefer_apify)

    transcript: Transcript
    if skip_transcription:
        transcript = Transcript(text="", segments=[])
    else:
        transcript = transcribe(video_path, out_dir / "audio", config)

    frames = [] if skip_frames else extract_key_frames(video_path, out_dir / "frames", max_frames=max_frames)

    analysis = analyze(metadata, transcript, frames, config)

    report_path = write_report(out_dir, metadata, transcript, frames, analysis)

    return PipelineResult(
        metadata=metadata,
        video_path=str(video_path),
        transcript=transcript,
        frames=frames,
        analysis=analysis,
        report_markdown_path=str(report_path),
    )
