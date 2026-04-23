"""Download a reel/short and collect metadata.

Primary backend: yt-dlp (works for Instagram Reels, Facebook Reels, TikTok, YouTube Shorts).
Optional backend: Apify (metadata-rich scraping for Instagram/Facebook). Enabled when the user
passes ``--use-apify`` and APIFY_TOKEN is set.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from urllib.parse import urlparse

from .config import Config
from .models import Comment, ReactionBreakdown, ReelMetadata


class DownloadError(RuntimeError):
    pass


def detect_platform(url: str) -> str:
    host = urlparse(url).netloc.lower().removeprefix("www.")
    if "instagram." in host:
        return "instagram"
    if "facebook." in host or "fb.watch" in host or "fb.com" in host:
        return "facebook"
    if "tiktok." in host:
        return "tiktok"
    if "youtube." in host or "youtu.be" in host:
        return "youtube"
    return "unknown"


def _extract_hashtags(text: str | None) -> list[str]:
    if not text:
        return []
    return sorted(set(re.findall(r"#([\w\u0400-\u04FF]+)", text)))


def _extract_mentions(text: str | None) -> list[str]:
    if not text:
        return []
    return sorted(set(re.findall(r"@([\w.]+)", text)))


def _shortcode_from_url(url: str, platform: str) -> str | None:
    """Best-effort shortcode extraction for Instagram/TikTok style URLs."""
    if platform == "instagram":
        m = re.search(r"/(reel|p|tv)/([^/?#]+)", url)
        if m:
            return m.group(2)
    if platform == "tiktok":
        m = re.search(r"/video/(\d+)", url)
        if m:
            return m.group(1)
    if platform == "youtube":
        m = re.search(r"(?:v=|shorts/|youtu\.be/)([A-Za-z0-9_-]{6,})", url)
        if m:
            return m.group(1)
    return None


def _metadata_from_ytdlp_info(info: dict, url: str) -> ReelMetadata:
    platform = detect_platform(url)
    caption = info.get("description") or info.get("title")
    return ReelMetadata(
        platform=platform,
        source_url=url,
        shortcode=info.get("id") or _shortcode_from_url(url, platform),
        author=info.get("uploader") or info.get("channel"),
        author_url=info.get("uploader_url") or info.get("channel_url"),
        caption=caption,
        hashtags=_extract_hashtags(caption),
        mentions=_extract_mentions(caption),
        duration_seconds=float(info["duration"]) if info.get("duration") else None,
        view_count=info.get("view_count"),
        like_count=info.get("like_count"),
        comment_count=info.get("comment_count"),
        share_count=info.get("repost_count") or info.get("share_count"),
        music_title=info.get("track"),
        music_author=info.get("artist"),
        posted_at=info.get("upload_date"),
        thumbnail_url=info.get("thumbnail"),
        extra={"raw_extractor": info.get("extractor")},
    )


def download_with_ytdlp(url: str, target_dir: Path) -> tuple[Path, ReelMetadata]:
    """Download the video using yt-dlp and return (path, metadata)."""
    # Imported lazily so the module stays importable without yt-dlp installed.
    from yt_dlp import YoutubeDL  # type: ignore

    target_dir.mkdir(parents=True, exist_ok=True)
    out_tmpl = str(target_dir / "%(id)s.%(ext)s")
    ydl_opts = {
        "outtmpl": out_tmpl,
        "format": "bv*+ba/b",
        "merge_output_format": "mp4",
        "noprogress": True,
        "quiet": True,
        "nocheckcertificate": True,
        "retries": 3,
    }
    with YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        if info is None:
            raise DownloadError(f"yt-dlp returned no info for {url}")
        # yt-dlp may return a playlist; collapse to the first entry.
        if "entries" in info:
            entries = [e for e in info["entries"] if e]
            if not entries:
                raise DownloadError(f"yt-dlp returned empty playlist for {url}")
            info = entries[0]
        filename = ydl.prepare_filename(info)
        # After merge, extension may have changed to mp4.
        candidate = Path(filename)
        if not candidate.exists():
            stem = candidate.with_suffix("")
            for ext in (".mp4", ".mkv", ".webm", ".mov"):
                if stem.with_suffix(ext).exists():
                    candidate = stem.with_suffix(ext)
                    break
        if not candidate.exists():
            raise DownloadError(f"Downloaded file not found for {url}")

    metadata = _metadata_from_ytdlp_info(info, url)
    # Persist raw info for debugging
    (target_dir / "ytdlp_info.json").write_text(
        json.dumps(info, ensure_ascii=False, default=str, indent=2), encoding="utf-8"
    )
    return candidate, metadata


# ---------- Apify backend (optional) ----------------------------------------------------------


def _apify_run_actor(config: Config, actor_id: str, run_input: dict, timeout_s: int = 300) -> list[dict]:
    """Run an Apify actor synchronously and return its dataset items."""
    from apify_client import ApifyClient  # type: ignore

    if not config.has_apify:
        raise DownloadError("APIFY_TOKEN is not set; cannot use Apify backend")

    client = ApifyClient(config.apify_token)
    actor = client.actor(actor_id)
    run = actor.call(run_input=run_input, timeout_secs=timeout_s)
    if run is None:
        raise DownloadError(f"Apify actor {actor_id} returned no run")
    dataset_id = run.get("defaultDatasetId")
    if not dataset_id:
        raise DownloadError(f"Apify actor {actor_id} produced no dataset")
    items = list(client.dataset(dataset_id).iterate_items())
    if not items:
        raise DownloadError(f"Apify actor {actor_id} returned no items")
    return items


def _download_file(url: str, dest: Path, timeout_s: int = 120) -> Path:
    import httpx

    dest.parent.mkdir(parents=True, exist_ok=True)
    with httpx.stream("GET", url, timeout=timeout_s, follow_redirects=True) as response:
        response.raise_for_status()
        with dest.open("wb") as fh:
            for chunk in response.iter_bytes():
                if chunk:
                    fh.write(chunk)
    return dest


_REACTION_KEY_ALIASES = {
    "like": ("like", "likes", "likeCount", "Like"),
    "love": ("love", "loves", "loveCount", "Love"),
    "haha": ("haha", "hahas", "Haha"),
    "wow": ("wow", "wows", "Wow"),
    "sad": ("sad", "sads", "Sad"),
    "angry": ("angry", "angries", "Angry"),
    "care": ("care", "cares", "Care"),
}


def _reactions_from_item(item: dict) -> ReactionBreakdown | None:
    """Attempt to parse a reactions breakdown from a raw Apify Facebook item."""
    raw = item.get("reactions") or item.get("reactionsBreakdown") or item.get("feedback", {}).get("reactions")
    if not isinstance(raw, dict):
        return None
    parsed: dict[str, int | None] = {}
    for field, aliases in _REACTION_KEY_ALIASES.items():
        for key in aliases:
            if key in raw and isinstance(raw[key], int):
                parsed[field] = raw[key]
                break
    if not parsed:
        return None
    return ReactionBreakdown(**parsed)


def _coerce_int(value: object) -> int | None:
    """Parse an int from int/float/str (Apify's FB comment scraper returns ``likesCount`` as str)."""
    if isinstance(value, bool):  # bool is a subclass of int — explicitly exclude
        return None
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str):
        s = value.strip().replace(",", "")
        if not s:
            return None
        # Handle "1.2K" / "2M" shorthand occasionally returned by scrapers.
        multipliers = {"k": 1_000, "m": 1_000_000, "b": 1_000_000_000}
        suffix = s[-1].lower() if s and s[-1].lower() in multipliers else None
        if suffix:
            try:
                return int(float(s[:-1]) * multipliers[suffix])
            except ValueError:
                return None
        try:
            return int(float(s))
        except ValueError:
            return None
    return None


def _comment_from_item(raw: dict) -> Comment | None:
    text = raw.get("text") or raw.get("content") or raw.get("commentText")
    if not text:
        return None
    author = (
        raw.get("profileName")  # apify/facebook-comments-scraper
        or raw.get("author")
        or raw.get("ownerUsername")
        or (raw.get("owner") or {}).get("username")
        or (raw.get("user") or {}).get("name")
    )
    like_count = _coerce_int(
        raw.get("likesCount")
        or raw.get("likes")
        or raw.get("likeCount")
        or (raw.get("feedback") or {}).get("reactionCount")
    )
    reply_count = _coerce_int(
        raw.get("repliesCount") or raw.get("replyCount") or raw.get("commentsCount")
    )
    posted_at = (
        raw.get("date")  # apify/facebook-comments-scraper
        or raw.get("timestamp")
        or raw.get("time")
        or raw.get("publishedAt")
    )
    return Comment(
        author=str(author) if author else None,
        text=str(text).strip(),
        like_count=like_count,
        reply_count=reply_count,
        posted_at=str(posted_at) if posted_at else None,
    )


def _comments_from_item(item: dict, limit: int) -> list[Comment]:
    """Some Apify actors return latestComments/topComments inline on the post item."""
    raw = (
        item.get("topComments")
        or item.get("latestComments")
        or item.get("comments")
        or []
    )
    if not isinstance(raw, list):
        return []
    parsed: list[Comment] = []
    for row in raw:
        if not isinstance(row, dict):
            continue
        comment = _comment_from_item(row)
        if comment:
            parsed.append(comment)
    # Sort by likes descending so "top" is actually top, then cap to limit.
    parsed.sort(key=lambda c: c.like_count or 0, reverse=True)
    return parsed[:limit]


def _metadata_from_apify_instagram(item: dict, url: str) -> ReelMetadata:
    caption = item.get("caption") or item.get("text")
    return ReelMetadata(
        platform="instagram",
        source_url=url,
        shortcode=item.get("shortCode") or item.get("shortcode") or _shortcode_from_url(url, "instagram"),
        author=(item.get("ownerUsername") or (item.get("owner") or {}).get("username")),
        author_url=item.get("ownerProfilePicUrl") and None,
        caption=caption,
        hashtags=item.get("hashtags") or _extract_hashtags(caption),
        mentions=item.get("mentions") or _extract_mentions(caption),
        duration_seconds=item.get("videoDuration"),
        view_count=item.get("videoViewCount") or item.get("videoPlayCount"),
        like_count=item.get("likesCount"),
        comment_count=item.get("commentsCount"),
        top_comments=_comments_from_item(item, limit=20),
        music_title=(item.get("musicInfo") or {}).get("song_name"),
        music_author=(item.get("musicInfo") or {}).get("artist_name"),
        posted_at=item.get("timestamp"),
        thumbnail_url=item.get("displayUrl"),
        extra={"apify_actor": "instagram"},
    )


def _metadata_from_apify_facebook(item: dict, url: str) -> ReelMetadata:
    caption = item.get("text") or item.get("description") or item.get("title")
    return ReelMetadata(
        platform="facebook",
        source_url=url,
        shortcode=item.get("id"),
        author=(item.get("user") or {}).get("name") or item.get("pageName"),
        caption=caption,
        hashtags=_extract_hashtags(caption),
        mentions=_extract_mentions(caption),
        duration_seconds=item.get("length") or item.get("duration"),
        view_count=item.get("viewsCount") or item.get("views"),
        like_count=item.get("likesCount") or item.get("reactionsCount"),
        comment_count=item.get("commentsCount"),
        share_count=item.get("sharesCount"),
        reactions=_reactions_from_item(item),
        top_comments=_comments_from_item(item, limit=20),
        posted_at=item.get("time") or item.get("publishedAt"),
        thumbnail_url=item.get("thumbnail") or item.get("thumbnailUrl"),
        extra={"apify_actor": "facebook"},
    )


def _fetch_top_comments_via_apify(
    url: str, platform: str, config: Config, limit: int, target_dir: Path
) -> list[Comment]:
    """Run a separate Apify comment-scraper actor to pull top comments.

    Returns [] on any failure — comments are a nice-to-have, not a blocker for the pipeline.
    """
    if not config.has_apify or limit <= 0:
        return []
    actor_id = (
        config.apify_instagram_comment_actor if platform == "instagram"
        else config.apify_facebook_comment_actor if platform == "facebook"
        else None
    )
    if not actor_id:
        return []
    if platform == "instagram":
        run_input = {"directUrls": [url], "resultsLimit": limit}
    else:
        run_input = {"startUrls": [{"url": url}], "resultsLimit": limit, "maxComments": limit}

    try:
        items = _apify_run_actor(config, actor_id, run_input, timeout_s=240)
    except Exception:
        return []

    comments: list[Comment] = []
    for row in items:
        if not isinstance(row, dict):
            continue
        comment = _comment_from_item(row)
        if comment:
            comments.append(comment)
    comments.sort(key=lambda c: c.like_count or 0, reverse=True)
    comments = comments[:limit]
    if comments:
        (target_dir / "apify_comments.json").write_text(
            json.dumps([c.model_dump() for c in comments], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    return comments


def download_with_apify(url: str, target_dir: Path, config: Config) -> tuple[Path, ReelMetadata]:
    platform = detect_platform(url)
    target_dir.mkdir(parents=True, exist_ok=True)

    if platform == "instagram":
        items = _apify_run_actor(
            config,
            config.apify_instagram_actor,
            {"username": [], "directUrls": [url], "resultsLimit": 1},
        )
        item = items[0]
        video_url = item.get("videoUrl") or item.get("videoUrlLowQuality")
        if not video_url:
            raise DownloadError("Apify Instagram actor did not return a videoUrl")
        video_path = _download_file(
            video_url, target_dir / f"{item.get('shortCode', 'reel')}.mp4"
        )
        metadata = _metadata_from_apify_instagram(item, url)
    elif platform == "facebook":
        items = _apify_run_actor(
            config, config.apify_facebook_actor, {"startUrls": [{"url": url}], "maxVideos": 1}
        )
        item = items[0]
        video_url = item.get("videoUrl") or item.get("hdUrl") or item.get("sdUrl")
        if not video_url:
            raise DownloadError("Apify Facebook actor did not return a videoUrl")
        video_path = _download_file(
            video_url, target_dir / f"{item.get('id', 'reel')}.mp4"
        )
        metadata = _metadata_from_apify_facebook(item, url)
    else:
        raise DownloadError(f"Apify backend not implemented for platform={platform}; use yt-dlp")

    (target_dir / "apify_item.json").write_text(
        json.dumps(item, ensure_ascii=False, default=str, indent=2), encoding="utf-8"
    )

    # If the post actor didn't inline comments, try a dedicated comment scraper.
    if not metadata.top_comments:
        metadata.top_comments = _fetch_top_comments_via_apify(
            url, platform, config, config.top_comments_limit, target_dir
        )
    return video_path, metadata


# ---------- Entry point -----------------------------------------------------------------------


def download_reel(
    url: str,
    target_dir: Path,
    config: Config,
    prefer_apify: bool = False,
) -> tuple[Path, ReelMetadata]:
    """Download a reel. When ``prefer_apify`` is True and APIFY_TOKEN is set, Apify is tried
    first (Instagram/Facebook only); otherwise yt-dlp is used. yt-dlp always acts as fallback.
    """
    platform = detect_platform(url)
    errors: list[str] = []

    if prefer_apify and config.has_apify and platform in {"instagram", "facebook"}:
        try:
            return download_with_apify(url, target_dir, config)
        except Exception as exc:  # noqa: BLE001 — surface full context below
            errors.append(f"apify: {exc}")

    try:
        return download_with_ytdlp(url, target_dir)
    except Exception as exc:  # noqa: BLE001
        errors.append(f"yt-dlp: {exc}")

    # Last-ditch retry with a short backoff
    time.sleep(2)
    try:
        return download_with_ytdlp(url, target_dir)
    except Exception as exc:  # noqa: BLE001
        errors.append(f"yt-dlp retry: {exc}")

    raise DownloadError(
        "Failed to download reel. Attempts:\n  - " + "\n  - ".join(errors)
    )
