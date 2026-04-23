"""Command-line interface."""

from __future__ import annotations

import sys
from pathlib import Path

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from .config import load_config
from .pipeline import run_pipeline

console = Console()


@click.command()
@click.argument("url", type=str)
@click.option(
    "--output-dir",
    "output_dir",
    type=click.Path(file_okay=False, path_type=Path),
    default=None,
    help="Root directory for output (default: ./output).",
)
@click.option("--env-file", type=click.Path(dir_okay=False, path_type=Path), default=None, help="Path to .env file.")
@click.option(
    "--use-apify",
    is_flag=True,
    default=False,
    help="Prefer Apify for metadata-rich Instagram/Facebook scraping when APIFY_TOKEN is set.",
)
@click.option(
    "--provider",
    type=click.Choice(["openai", "anthropic"]),
    default=None,
    help="Override LLM provider for this run.",
)
@click.option(
    "--transcribe",
    "transcribe_backend",
    type=click.Choice(["openai", "local"]),
    default=None,
    help="Override transcription backend for this run.",
)
@click.option(
    "--model",
    type=str,
    default=None,
    help="Override LLM model (e.g. gpt-4o-mini for ~15x cheaper analysis; claude-3-5-haiku-latest).",
)
@click.option(
    "--with-transcription/--no-transcription",
    "with_transcription",
    default=False,
    show_default=True,
    help="Transcribe the audio track before analysis (off by default — costs Whisper time/$).",
)
@click.option("--skip-frames", is_flag=True, default=False)
@click.option("--max-frames", type=int, default=8, show_default=True)
def main(
    url: str,
    output_dir: Path | None,
    env_file: Path | None,
    use_apify: bool,
    provider: str | None,
    transcribe_backend: str | None,
    model: str | None,
    with_transcription: bool,
    skip_frames: bool,
    max_frames: int,
) -> None:
    """Download a Reel and produce a detailed marketing analysis."""
    import os

    if provider:
        os.environ["LLM_PROVIDER"] = provider
    if transcribe_backend:
        os.environ["TRANSCRIBE_BACKEND"] = transcribe_backend
    if model:
        # Apply to whichever provider will be used this run.
        resolved_provider = provider or os.environ.get("LLM_PROVIDER", "openai").lower()
        if resolved_provider == "anthropic":
            os.environ["ANTHROPIC_MODEL"] = model
        else:
            os.environ["OPENAI_MODEL"] = model

    config = load_config(env_file=env_file, output_root=output_dir)

    console.print(Panel.fit(f"[bold]Analyzing[/bold]: {url}", border_style="cyan"))

    try:
        result = run_pipeline(
            url,
            config,
            prefer_apify=use_apify,
            skip_transcription=not with_transcription,
            skip_frames=skip_frames,
            max_frames=max_frames,
        )
    except Exception as exc:
        console.print(f"[bold red]Pipeline failed:[/bold red] {exc}")
        raise SystemExit(1) from exc

    md = result.metadata
    table = Table(title="Reel metadata", show_header=False)
    table.add_row("Platform", md.platform)
    table.add_row("Author", md.author or "—")
    table.add_row("Duration", f"{md.duration_seconds or '—'} s")
    table.add_row("Views", f"{md.view_count or '—'}")
    table.add_row("Likes", f"{md.like_count or '—'}")
    table.add_row("Comments", f"{md.comment_count or '—'}")
    table.add_row("Engagement rate", f"{(md.engagement_rate or 0) * 100:.2f}%" if md.engagement_rate else "—")
    console.print(table)

    console.print(
        Panel.fit(
            f"[bold green]Report:[/bold green] {result.report_markdown_path}\n"
            f"[bold]Video:[/bold] {result.video_path}\n"
            f"[bold]Hook:[/bold] {result.analysis.hook.get('text', '—') if isinstance(result.analysis.hook, dict) else '—'}",
            border_style="green",
        )
    )


if __name__ == "__main__":
    sys.exit(main())
