"""Tests for pure-Python helpers that do not require network access."""

from __future__ import annotations

from reels_analyzer.downloader import (
    _comment_from_item,
    _comments_from_item,
    _extract_hashtags,
    _extract_mentions,
    _reactions_from_item,
    _shortcode_from_url,
    detect_platform,
)


def test_detect_platform_instagram():
    assert detect_platform("https://www.instagram.com/reel/ABC123/") == "instagram"


def test_detect_platform_facebook():
    assert detect_platform("https://www.facebook.com/reel/12345") == "facebook"
    assert detect_platform("https://fb.watch/xyz/") == "facebook"


def test_detect_platform_tiktok():
    assert detect_platform("https://www.tiktok.com/@user/video/12345") == "tiktok"


def test_detect_platform_youtube():
    assert detect_platform("https://www.youtube.com/shorts/abcDEF12345") == "youtube"
    assert detect_platform("https://youtu.be/abcDEF12345") == "youtube"


def test_detect_platform_unknown():
    assert detect_platform("https://example.com/video") == "unknown"


def test_extract_hashtags_latin_and_cyrillic():
    caption = "Check this out! #marketing #рилсы #SMM2024"
    assert _extract_hashtags(caption) == ["SMM2024", "marketing", "рилсы"]


def test_extract_hashtags_empty():
    assert _extract_hashtags(None) == []
    assert _extract_hashtags("") == []


def test_extract_mentions():
    caption = "Thanks @alice and @bob.jones!"
    assert _extract_mentions(caption) == ["alice", "bob.jones"]


def test_shortcode_instagram():
    assert _shortcode_from_url("https://www.instagram.com/reel/CxYz123/", "instagram") == "CxYz123"
    assert _shortcode_from_url("https://www.instagram.com/p/AbCdEfG/?utm=1", "instagram") == "AbCdEfG"


def test_shortcode_tiktok():
    assert _shortcode_from_url("https://www.tiktok.com/@u/video/7123456789012345678", "tiktok") == "7123456789012345678"


def test_shortcode_youtube():
    assert _shortcode_from_url("https://www.youtube.com/shorts/dQw4w9WgXcQ", "youtube") == "dQw4w9WgXcQ"
    assert _shortcode_from_url("https://youtu.be/dQw4w9WgXcQ", "youtube") == "dQw4w9WgXcQ"


def test_comment_from_item_parses_fields():
    raw = {"text": "nice one", "ownerUsername": "alice", "likesCount": 12, "timestamp": "2025-01-01"}
    comment = _comment_from_item(raw)
    assert comment is not None
    assert comment.text == "nice one"
    assert comment.author == "alice"
    assert comment.like_count == 12
    assert comment.posted_at == "2025-01-01"


def test_comment_from_item_returns_none_without_text():
    assert _comment_from_item({"author": "alice"}) is None


def test_comments_from_item_sorted_by_likes_and_limited():
    item = {
        "latestComments": [
            {"text": "low", "likesCount": 1},
            {"text": "high", "likesCount": 100},
            {"text": "mid", "likesCount": 10},
        ],
    }
    comments = _comments_from_item(item, limit=2)
    assert len(comments) == 2
    assert comments[0].text == "high"
    assert comments[1].text == "mid"


def test_comments_from_item_handles_missing_or_bad_data():
    assert _comments_from_item({}, limit=5) == []
    assert _comments_from_item({"comments": "not a list"}, limit=5) == []
    assert _comments_from_item({"comments": [{"noop": 1}]}, limit=5) == []


def test_reactions_from_item_facebook_breakdown():
    item = {"reactions": {"like": 100, "love": 20, "haha": 5, "unused": "no"}}
    reactions = _reactions_from_item(item)
    assert reactions is not None
    assert reactions.like == 100
    assert reactions.love == 20
    assert reactions.haha == 5
    assert reactions.total == 125


def test_reactions_from_item_missing_returns_none():
    assert _reactions_from_item({}) is None
    assert _reactions_from_item({"reactions": "bad"}) is None
