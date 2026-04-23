"""Runtime configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Config:
    llm_provider: str
    openai_api_key: str | None
    openai_model: str
    openai_transcribe_model: str
    anthropic_api_key: str | None
    anthropic_model: str
    transcribe_backend: str
    apify_token: str | None
    apify_instagram_actor: str
    apify_facebook_actor: str
    apify_instagram_comment_actor: str
    apify_facebook_comment_actor: str
    top_comments_limit: int
    output_root: Path

    @property
    def has_openai(self) -> bool:
        return bool(self.openai_api_key)

    @property
    def has_anthropic(self) -> bool:
        return bool(self.anthropic_api_key)

    @property
    def has_apify(self) -> bool:
        return bool(self.apify_token)


def load_config(env_file: str | os.PathLike[str] | None = None, output_root: Path | None = None) -> Config:
    """Load configuration from a .env file (if present) and the environment."""
    if env_file:
        load_dotenv(env_file, override=False)
    else:
        load_dotenv(override=False)

    return Config(
        llm_provider=os.getenv("LLM_PROVIDER", "openai").strip().lower(),
        openai_api_key=os.getenv("OPENAI_API_KEY") or None,
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o"),
        openai_transcribe_model=os.getenv("OPENAI_TRANSCRIBE_MODEL", "whisper-1"),
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY") or None,
        anthropic_model=os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-latest"),
        transcribe_backend=os.getenv("TRANSCRIBE_BACKEND", "openai").strip().lower(),
        apify_token=os.getenv("APIFY_TOKEN") or None,
        apify_instagram_actor=os.getenv("APIFY_INSTAGRAM_ACTOR", "apify/instagram-reel-scraper"),
        apify_facebook_actor=os.getenv("APIFY_FACEBOOK_ACTOR", "apify/facebook-video-scraper"),
        apify_instagram_comment_actor=os.getenv(
            "APIFY_INSTAGRAM_COMMENT_ACTOR", "apify/instagram-comment-scraper"
        ),
        apify_facebook_comment_actor=os.getenv(
            "APIFY_FACEBOOK_COMMENT_ACTOR", "apify/facebook-comments-scraper"
        ),
        top_comments_limit=int(os.getenv("TOP_COMMENTS_LIMIT", "20")),
        output_root=Path(output_root) if output_root else Path("output"),
    )
