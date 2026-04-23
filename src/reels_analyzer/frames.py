"""Extract key frames from the video for visual analysis."""

from __future__ import annotations

import subprocess
from pathlib import Path

from .models import FrameDescription


class FrameExtractionError(RuntimeError):
    pass


def _ffprobe_duration(video_path: Path) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(video_path),
    ]
    try:
        result = subprocess.run(cmd, check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as exc:
        raise FrameExtractionError(f"ffprobe failed: {exc.stderr}") from exc
    try:
        return float(result.stdout.strip())
    except ValueError as exc:
        raise FrameExtractionError(f"ffprobe returned non-numeric duration: {result.stdout!r}") from exc


def extract_key_frames(
    video_path: Path,
    out_dir: Path,
    max_frames: int = 8,
    min_interval_s: float = 1.0,
) -> list[FrameDescription]:
    """Sample up to ``max_frames`` evenly-spaced frames (plus the opening hook).

    Returns a list of FrameDescription without the ``description`` field populated;
    the visual analyzer fills that in.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    duration = _ffprobe_duration(video_path)
    if duration <= 0:
        return []

    # Always grab a frame at t=0.5s (hook) and the last full second.
    timestamps = [0.5]
    if duration > 2.0:
        step = max(min_interval_s, duration / max_frames)
        t = step
        while t < duration - 0.5 and len(timestamps) < max_frames - 1:
            timestamps.append(round(t, 2))
            t += step
        timestamps.append(round(max(0.5, duration - 0.5), 2))

    frames: list[FrameDescription] = []
    for idx, ts in enumerate(timestamps):
        frame_path = out_dir / f"frame_{idx:02d}_{ts:.2f}s.jpg"
        cmd = [
            "ffmpeg",
            "-y",
            "-ss",
            str(ts),
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            "-q:v",
            "3",
            "-vf",
            "scale='min(1024,iw)':-2",
            str(frame_path),
        ]
        try:
            subprocess.run(cmd, check=True, capture_output=True)
        except subprocess.CalledProcessError as exc:
            raise FrameExtractionError(
                f"ffmpeg frame extraction failed at t={ts}s: {exc.stderr.decode(errors='ignore')}"
            ) from exc
        if frame_path.exists():
            frames.append(FrameDescription(timestamp=ts, path=str(frame_path)))
    return frames
