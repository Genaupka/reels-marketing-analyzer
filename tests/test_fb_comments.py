"""Tests for the minimal fb-comments CLI and helpers."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from reels_analyzer.config import Config
from reels_analyzer.downloader import DownloadError
from reels_analyzer.fb_comments import (
    CommentPayload,
    _output_dir_for_url,
    _write_batch_csv,
    _write_json_payload,
    fetch_fb_comments,
    main,
)
from reels_analyzer.models import Comment


def _make_config(tmp_path: Path, *, apify: bool = True) -> Config:
    return Config(
        openai_api_key=None,
        openai_model="gpt-4o",
        openai_transcribe_model="whisper-1",
        anthropic_api_key=None,
        anthropic_model="claude-3-5-sonnet-latest",
        apify_token="test-token" if apify else None,
        llm_provider="openai",
        transcribe_backend="openai",
        apify_instagram_actor="apify/instagram-reel-scraper",
        apify_facebook_actor="apify/facebook-video-scraper",
        apify_instagram_comment_actor="apify/instagram-comment-scraper",
        apify_facebook_comment_actor="apify/facebook-comments-scraper",
        top_comments_limit=20,
        output_root=tmp_path,
    )


def test_fetch_fb_comments_rejects_non_facebook_url(tmp_path):
    config = _make_config(tmp_path)
    with pytest.raises(DownloadError, match="Facebook"):
        fetch_fb_comments("https://www.instagram.com/reel/abc/", config)


def test_fetch_fb_comments_requires_apify_token(tmp_path):
    config = _make_config(tmp_path, apify=False)
    with pytest.raises(DownloadError, match="APIFY_TOKEN"):
        fetch_fb_comments("https://www.facebook.com/reel/X/", config)


def test_fetch_fb_comments_returns_sorted_top_n(tmp_path, monkeypatch):
    """End-to-end stub: fake Apify returns raw comments; we get them sorted + capped to limit."""
    config = _make_config(tmp_path)
    raw_comments = [
        {"text": "cheap one", "profileName": "a", "likesCount": "1"},
        {"text": "best one", "profileName": "b", "likesCount": "100"},
        {"text": "middle one", "profileName": "c", "likesCount": 25},
    ]

    def fake_apify_run_actor(config_, actor_id, run_input, timeout_s=300):
        return raw_comments

    monkeypatch.setattr("reels_analyzer.fb_comments._apify_run_actor", fake_apify_run_actor)

    payload = fetch_fb_comments("https://www.facebook.com/reel/X/", config, limit=2)
    # comment_count reflects how many items the scraper returned in total.
    assert payload.comment_count == 3
    assert [c.text for c in payload.top_comments] == ["best one", "middle one"]
    # Verify the string likesCount was parsed to int.
    assert payload.top_comments[0].like_count == 100


def test_fetch_fb_comments_sets_count_to_len(tmp_path, monkeypatch):
    config = _make_config(tmp_path)
    raw_comments = [
        {"text": "hi", "profileName": "a", "likesCount": 3},
        {"text": "ho", "profileName": "b", "likesCount": 1},
    ]

    def fake_apify_run_actor(config_, actor_id, run_input, timeout_s=300):
        return raw_comments

    monkeypatch.setattr("reels_analyzer.fb_comments._apify_run_actor", fake_apify_run_actor)
    payload = fetch_fb_comments("https://www.facebook.com/reel/X/", config, limit=10)
    assert payload.comment_count == 2
    assert len(payload.top_comments) == 2


def test_fetch_fb_comments_parses_apify_comment_scraper_native_fields(tmp_path, monkeypatch):
    """The real apify/facebook-comments-scraper uses profileName/likesCount(str)/date."""
    config = _make_config(tmp_path)
    raw_comments = [
        {
            "text": "Great recipe!",
            "profileName": "Jane Doe",
            "likesCount": "538",      # actor returns string
            "commentsCount": 34,       # per-comment reply count
            "date": "2026-03-29T00:15:22.000Z",
        }
    ]

    def fake_apify_run_actor(config_, actor_id, run_input, timeout_s=300):
        return raw_comments

    monkeypatch.setattr("reels_analyzer.fb_comments._apify_run_actor", fake_apify_run_actor)
    payload = fetch_fb_comments("https://www.facebook.com/reel/X/", config, limit=20)
    assert len(payload.top_comments) == 1
    c = payload.top_comments[0]
    assert c.author == "Jane Doe"
    assert c.like_count == 538
    assert c.reply_count == 34
    assert c.posted_at == "2026-03-29T00:15:22.000Z"


def test_write_json_payload_has_expected_shape(tmp_path):
    payload = CommentPayload(
        source_url="https://www.facebook.com/reel/1/",
        comment_count=42,
        top_comments=[
            Comment(author="alice", text="great", like_count=10),
            Comment(author="bob", text="meh", like_count=3),
        ],
    )
    out_dir = tmp_path / "facebook" / "reel-1"
    out_dir.mkdir(parents=True)
    path = _write_json_payload(payload, out_dir)
    assert path.name == "comments.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["source_url"].endswith("reel/1/")
    assert data["comment_count"] == 42
    assert data["top_comments"][0]["author"] == "alice"
    assert data["top_comments"][0]["like_count"] == 10
    assert data["top_comments"][1]["text"] == "meh"


def test_write_batch_csv_pads_rows_and_flattens_top_comments(tmp_path):
    payloads = [
        CommentPayload(
            source_url="https://www.facebook.com/reel/1/",
            comment_count=2,
            top_comments=[
                Comment(author="a", text="first", like_count=9),
                Comment(author="b", text="second", like_count=1),
            ],
        ),
        CommentPayload(
            source_url="https://www.facebook.com/reel/2/",
            comment_count=None,
            top_comments=[],
        ),
    ]
    path = _write_batch_csv(payloads, tmp_path / "batch_summary.csv", top_cols=3)
    content = path.read_text(encoding="utf-8").splitlines()
    assert content[0].startswith("url,comment_count,top_1_author")
    # Row 1: has 2 top comments, third triple should be empty padding.
    assert "reel/1/" in content[1]
    assert ",first," in content[1] or ",\"first\"," in content[1]
    # Row 2: no comments, all top_*_ cells empty; comment_count empty.
    assert content[2].startswith("https://www.facebook.com/reel/2/,,")


def test_cli_rejects_missing_url_and_batch(tmp_path):
    runner = CliRunner()
    result = runner.invoke(main, [])
    assert result.exit_code != 0
    assert "exactly one" in result.output.lower() or "usage" in result.output.lower()


def test_cli_rejects_both_url_and_batch(tmp_path):
    urls_file = tmp_path / "urls.txt"
    urls_file.write_text("https://www.facebook.com/reel/1/\n")
    runner = CliRunner()
    result = runner.invoke(
        main,
        ["https://www.facebook.com/reel/1/", "--batch", str(urls_file)],
    )
    assert result.exit_code != 0
    assert "exactly one" in result.output.lower()


def test_cli_single_url_writes_json(tmp_path, monkeypatch):
    raw_comments = [
        {"text": "nice", "profileName": "a", "likesCount": 5},
        {"text": "cool", "profileName": "b", "likesCount": 2},
    ]

    def fake_apify_run_actor(config_, actor_id, run_input, timeout_s=300):
        return raw_comments

    monkeypatch.setattr("reels_analyzer.fb_comments._apify_run_actor", fake_apify_run_actor)
    monkeypatch.setenv("APIFY_TOKEN", "test-token")

    runner = CliRunner()
    result = runner.invoke(
        main,
        [
            "https://www.facebook.com/reel/XYZ/",
            "--output-dir",
            str(tmp_path),
            "--limit",
            "3",
        ],
    )
    assert result.exit_code == 0, result.output
    produced = list(tmp_path.rglob("comments.json"))
    assert len(produced) == 1
    data = json.loads(produced[0].read_text(encoding="utf-8"))
    assert data["comment_count"] == 2
    assert len(data["top_comments"]) == 2
    assert data["top_comments"][0]["text"] == "nice"
    assert data["top_comments"][0]["author"] == "a"


def test_cli_batch_writes_jsons_and_csv(tmp_path, monkeypatch):
    urls = [
        "https://www.facebook.com/reel/1/",
        "https://www.facebook.com/reel/2/",
    ]
    urls_file = tmp_path / "urls.txt"
    urls_file.write_text("\n".join(urls) + "\n# comment-line ignored\n")

    call_count = {"posts": 0}

    def fake_apify_run_actor(config_, actor_id, run_input, timeout_s=300):
        if "comments" in actor_id:
            return [{"text": "first", "ownerUsername": "a", "likesCount": 10}]
        call_count["posts"] += 1
        return [{"commentsCount": 5 * call_count["posts"]}]

    monkeypatch.setattr("reels_analyzer.fb_comments._apify_run_actor", fake_apify_run_actor)
    monkeypatch.setenv("APIFY_TOKEN", "test-token")

    runner = CliRunner()
    result = runner.invoke(
        main,
        [
            "--batch",
            str(urls_file),
            "--output-dir",
            str(tmp_path),
            "--limit",
            "5",
        ],
    )
    assert result.exit_code == 0, result.output
    summary = tmp_path / "batch_summary.csv"
    assert summary.exists()
    rows = summary.read_text(encoding="utf-8").splitlines()
    assert len(rows) == 3  # header + 2 urls
    # Both URLs produced their own comments.json.
    assert len(list(tmp_path.rglob("comments.json"))) == 2


def test_output_dir_for_url_groups_by_facebook(tmp_path):
    d = _output_dir_for_url(tmp_path, "https://www.facebook.com/reel/abc/")
    assert d.parent == tmp_path / "facebook"
    assert d.is_dir()
