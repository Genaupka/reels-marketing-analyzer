"""Minimal CLI: scrape a Facebook Reel and dump top comments as JSON.

This is a lean tool meant to be merged into an existing marketing-analysis
combine. It does NOT download the video, NOT transcribe, NOT call any LLM.

Given a Facebook Reel URL, it returns:
    {
      "source_url": "...",
      "comment_count": int | null,
      "top_comments": [
          {"author": str | null, "text": str, "like_count": int | null,
           "reply_count": int | null, "posted_at": str | null}, ...
      ]
    }

Under the hood it uses the same Apify actors as the full analyzer:
``apify/facebook-video-scraper`` for ``comment_count`` and
``apify/facebook-comments-scraper`` for the actual comment texts.
"""

from __future__ import annotations

import csv
import json
import sys
from dataclasses import dataclass
from pathlib import Path

import click
from slugify import slugify

from .config import Config, load_config
from .downloader import (
    DownloadError,
    _apify_run_actor,
    _comment_from_item,
    detect_platform,
)
from .models import Comment

# We scrape this many comments upstream, then slice to the user's requested ``limit``
# so the top-N is actually the top by likes (and so ``comment_count`` is meaningful for
# reels with a few hundred comments). If a reel has more comments than this cap the
# ``comment_count`` is effectively "at least N" — users can bump ``--limit`` to raise it.
_UPSTREAM_FETCH_CAP = 200
_UPSTREAM_FETCH_MULTIPLIER = 10


@dataclass
class CommentPayload:
    """Lightweight container for JSON output."""

    source_url: str
    comment_count: int | None
    top_comments: list[Comment]

    def to_dict(self) -> dict:
        return {
            "source_url": self.source_url,
            "comment_count": self.comment_count,
            "top_comments": [c.model_dump() for c in self.top_comments],
        }


# ---------- Fetching -----------------------------------------------------


def _fetch_all_comments(url: str, config: Config, fetch_limit: int) -> list[Comment]:
    """Call the FB comment scraper once and return all parsed comments (unsorted)."""
    if not config.has_apify:
        return []
    items = _apify_run_actor(
        config,
        config.apify_facebook_comment_actor,
        {
            "startUrls": [{"url": url}],
            "resultsLimit": fetch_limit,
            "maxComments": fetch_limit,
        },
        timeout_s=240,
    )
    parsed: list[Comment] = []
    for row in items:
        if not isinstance(row, dict):
            continue
        comment = _comment_from_item(row)
        if comment:
            parsed.append(comment)
    return parsed


def fetch_fb_comments(url: str, config: Config, limit: int = 20) -> CommentPayload:
    """Return ``CommentPayload`` for a single Facebook Reel URL.

    Sets ``comment_count`` to the number of comments the Apify actor returned on a
    single run. For reels under the internal ``fetch_cap`` this equals the true
    count; for larger reels raise ``limit`` to scan more.
    """
    if detect_platform(url) != "facebook":
        raise DownloadError(f"fb-comments only supports Facebook URLs, got: {url}")
    if not config.has_apify:
        raise DownloadError(
            "APIFY_TOKEN is not set; fb-comments requires Apify to fetch comments."
        )
    fetch_limit = max(limit, min(_UPSTREAM_FETCH_CAP, limit * _UPSTREAM_FETCH_MULTIPLIER))
    all_comments = _fetch_all_comments(url, config, fetch_limit)
    all_comments.sort(key=lambda c: c.like_count or 0, reverse=True)
    return CommentPayload(
        source_url=url,
        comment_count=len(all_comments) or None,
        top_comments=all_comments[:limit],
    )


# ---------- Output helpers ----------------------------------------------


def _output_dir_for_url(root: Path, url: str) -> Path:
    slug = slugify(url, max_length=80)
    target = root / "facebook" / slug
    target.mkdir(parents=True, exist_ok=True)
    return target


def _write_json_payload(payload: CommentPayload, out_dir: Path) -> Path:
    path = out_dir / "comments.json"
    path.write_text(
        json.dumps(payload.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path


def _write_batch_csv(payloads: list[CommentPayload], path: Path, top_cols: int) -> Path:
    """Write a flat CSV summary for batch runs: one row per URL.

    Columns: url, comment_count, top_{i}_author, top_{i}_likes, top_{i}_text ...
    """
    headers = ["url", "comment_count"]
    for i in range(1, top_cols + 1):
        headers.extend([f"top_{i}_author", f"top_{i}_likes", f"top_{i}_text"])
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(headers)
        for p in payloads:
            row: list = [p.source_url, p.comment_count if p.comment_count is not None else ""]
            for i in range(top_cols):
                if i < len(p.top_comments):
                    c = p.top_comments[i]
                    row.extend([c.author or "", c.like_count or "", c.text.replace("\n", " ")])
                else:
                    row.extend(["", "", ""])
            writer.writerow(row)
    return path


def _iter_urls(path: Path):
    """Yield non-empty, non-comment URLs from a plain text file."""
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        yield line


# ---------- CLI ---------------------------------------------------------


@click.command()
@click.argument("url", required=False, type=str)
@click.option(
    "--batch",
    "batch_file",
    type=click.Path(dir_okay=False, path_type=Path, exists=True),
    default=None,
    help="Plain-text file with one Facebook Reel URL per line (# comments allowed).",
)
@click.option(
    "--output-dir",
    "output_dir",
    type=click.Path(file_okay=False, path_type=Path),
    default=None,
    help="Root directory for output (default: ./output).",
)
@click.option(
    "--env-file",
    type=click.Path(dir_okay=False, path_type=Path),
    default=None,
    help="Path to .env with APIFY_TOKEN / APIFY_FACEBOOK_* env vars.",
)
@click.option(
    "--limit", type=int, default=20, show_default=True, help="How many top comments to keep."
)
@click.option(
    "--csv/--no-csv",
    "write_csv",
    default=True,
    show_default=True,
    help="In batch mode, also write batch_summary.csv alongside the per-URL JSON files.",
)
def main(
    url: str | None,
    batch_file: Path | None,
    output_dir: Path | None,
    env_file: Path | None,
    limit: int,
    write_csv: bool,
) -> None:
    """Pull top-N Facebook Reel comments + comment_count, save as JSON per URL."""
    if bool(url) == bool(batch_file):
        raise click.UsageError("Provide exactly one of URL or --batch <file>.")

    config = load_config(env_file=env_file, output_root=output_dir)
    root = Path(output_dir) if output_dir else config.output_root

    urls = [url] if url else list(_iter_urls(batch_file))
    if not urls:
        raise click.UsageError("No URLs to process.")

    payloads: list[CommentPayload] = []
    for target_url in urls:
        click.echo(f"→ {target_url}")
        try:
            payload = fetch_fb_comments(target_url, config, limit=limit)
        except DownloadError as exc:
            click.echo(f"  ! {exc}", err=True)
            continue
        except Exception as exc:  # noqa: BLE001
            click.echo(f"  ! unexpected: {exc}", err=True)
            continue
        out_dir = _output_dir_for_url(root, target_url)
        json_path = _write_json_payload(payload, out_dir)
        click.echo(
            f"  comments={payload.comment_count if payload.comment_count is not None else '?'}"
            f", top={len(payload.top_comments)} → {json_path}"
        )
        payloads.append(payload)

    if batch_file and write_csv and payloads:
        summary = root / "batch_summary.csv"
        _write_batch_csv(payloads, summary, top_cols=limit)
        click.echo(f"✓ batch summary: {summary}")


if __name__ == "__main__":
    sys.exit(main())
