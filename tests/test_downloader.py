"""Tests for pure-Python helpers that do not require network access."""

from __future__ import annotations

from reels_analyzer.downloader import (
    _extract_hashtags,
    _extract_mentions,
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
