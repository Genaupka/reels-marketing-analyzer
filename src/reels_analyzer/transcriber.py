"""Transcribe the reel's audio via OpenAI Whisper API or a local faster-whisper model."""

from __future__ import annotations

import subprocess
from pathlib import Path

from .config import Config
from .models import Transcript, TranscriptSegment


class TranscriptionError(RuntimeError):
    pass


def extract_audio(video_path: Path, out_dir: Path) -> Path:
    """Extract mono 16 kHz m4a audio track using ffmpeg for transcription."""
    out_dir.mkdir(parents=True, exist_ok=True)
    audio_path = out_dir / (video_path.stem + ".m4a")
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(video_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "aac",
        "-b:a",
        "96k",
        str(audio_path),
    ]
    try:
        subprocess.run(cmd, check=True, capture_output=True)
    except subprocess.CalledProcessError as exc:
        raise TranscriptionError(f"ffmpeg audio extraction failed: {exc.stderr.decode(errors='ignore')}") from exc
    return audio_path


def transcribe_openai(audio_path: Path, config: Config) -> Transcript:
    if not config.has_openai:
        raise TranscriptionError("OPENAI_API_KEY not set; cannot use OpenAI transcription backend")
    from openai import OpenAI

    client = OpenAI(api_key=config.openai_api_key)
    with audio_path.open("rb") as fh:
        response = client.audio.transcriptions.create(
            model=config.openai_transcribe_model,
            file=fh,
            response_format="verbose_json",
            temperature=0,
        )
    # The SDK returns a pydantic-like object with `.text`, `.language`, `.segments`.
    segments: list[TranscriptSegment] = []
    raw_segments = getattr(response, "segments", None) or []
    for seg in raw_segments:
        if isinstance(seg, dict):
            segments.append(
                TranscriptSegment(
                    start=float(seg.get("start", 0.0)),
                    end=float(seg.get("end", 0.0)),
                    text=str(seg.get("text", "")).strip(),
                )
            )
        else:
            segments.append(
                TranscriptSegment(
                    start=float(getattr(seg, "start", 0.0)),
                    end=float(getattr(seg, "end", 0.0)),
                    text=str(getattr(seg, "text", "")).strip(),
                )
            )
    return Transcript(
        language=getattr(response, "language", None),
        text=getattr(response, "text", "") or "",
        segments=segments,
    )


def transcribe_local(audio_path: Path, model_size: str = "base") -> Transcript:
    try:
        from faster_whisper import WhisperModel  # type: ignore
    except ImportError as exc:  # pragma: no cover — optional dep
        raise TranscriptionError(
            "faster-whisper not installed. Install with: pip install 'reels-marketing-analyzer[local-whisper]'"
        ) from exc

    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments_iter, info = model.transcribe(str(audio_path), beam_size=1, vad_filter=True)
    segments: list[TranscriptSegment] = []
    text_parts: list[str] = []
    for seg in segments_iter:
        segments.append(TranscriptSegment(start=seg.start, end=seg.end, text=seg.text.strip()))
        text_parts.append(seg.text.strip())
    return Transcript(language=info.language, text=" ".join(text_parts).strip(), segments=segments)


def transcribe(video_path: Path, work_dir: Path, config: Config) -> Transcript:
    audio_path = extract_audio(video_path, work_dir)
    backend = config.transcribe_backend
    if backend == "openai":
        return transcribe_openai(audio_path, config)
    if backend == "local":
        return transcribe_local(audio_path)
    raise TranscriptionError(f"Unknown TRANSCRIBE_BACKEND={backend!r}")
