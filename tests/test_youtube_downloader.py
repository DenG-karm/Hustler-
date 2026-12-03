"""YouTubeDownloader: gerçek in-process yt-dlp / URL / çıktı sözleşmesi testleri."""

import asyncio
from pathlib import Path
import time

import pytest

from services.core.hustler.infrastructure.youtube_downloader import (
    YouTubeDownloader,
    YouTubeDownloadError,
    validate_youtube_url,
)

URL = "https://www.youtube.com/watch?v=jNQXAC9IVRw"


def _patch_ydl(
    monkeypatch: pytest.MonkeyPatch,
    *,
    result_path: Path | None = None,
    exc: Exception | None = None,
    sleep_sec: float = 0.0,
) -> list[dict[str, object]]:
    calls: list[dict[str, object]] = []

    class FakeYdl:
        def __init__(self, opts: dict[str, object]) -> None:
            self.opts = opts
            calls.append(opts)

        def __enter__(self) -> "FakeYdl":
            return self

        def __exit__(self, *_a: object) -> None:
            return None

        def extract_info(self, url: str, download: bool = True) -> dict[str, object]:
            _ = (url, download)
            if sleep_sec > 0:
                time.sleep(sleep_sec)
            if exc is not None:
                raise exc
            if result_path is None:
                return {}
            return {"requested_downloads": [{"filepath": str(result_path)}]}

        def prepare_filename(self, _info: object) -> str:
            return str(result_path) if result_path is not None else ""

    monkeypatch.setattr("services.core.hustler.infrastructure.youtube_downloader.yt_dlp.YoutubeDL", FakeYdl)
    return calls


@pytest.mark.parametrize(
    "url",
    [
        "http://www.youtube.com/watch?v=x",
        "https://evil.example.com/watch?v=x",
        "https://youtube.com.evil.example/watch?v=x",
        "--exec=calc",
        "file:///C:/secret.mp4",
        "",
    ],
)
def test_rejects_non_youtube_or_non_https_urls(url: str) -> None:
    with pytest.raises(ValueError, match="YouTube"):
        validate_youtube_url(url)


@pytest.mark.parametrize("host", ["youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"])
def test_accepts_youtube_hosts(host: str) -> None:
    url = f"https://{host}/watch?v=abc"
    assert validate_youtube_url(url) == url


def test_audio_args_extract_mp3_and_terminate_options_before_url() -> None:
    args = YouTubeDownloader.build_args(URL, "audio", "out/%(id)s.%(ext)s")

    assert args[-2:] == ["--", URL]
    assert args[args.index("-x") : args.index("-x") + 3] == ["-x", "--audio-format", "mp3"]
    assert "--no-playlist" in args


def test_video_args_merge_to_mp4_and_cap_short_side_at_1080() -> None:
    args = YouTubeDownloader.build_args(URL, "video", "o")

    assert args[args.index("--merge-output-format") + 1] == "mp4"
    assert args[args.index("-S") + 1].startswith("res:1080")
    assert "height<=" not in args[args.index("-f") + 1]
    assert "-x" not in args


async def test_download_returns_path_from_ydl_extract_info(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media = tmp_path / "dl" / "abc.mp4"
    media.parent.mkdir()
    media.write_bytes(b"MP4DATA")
    calls = _patch_ydl(monkeypatch, result_path=media)

    path = await YouTubeDownloader(str(tmp_path / "dl")).download(URL, "video")

    assert path == str(media)
    assert calls[0]["merge_output_format"] == "mp4"
    assert calls[0]["noplaylist"] is True


async def test_download_failure_raises_youtube_download_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_ydl(monkeypatch, exc=RuntimeError("ERROR: Video unavailable"))

    with pytest.raises(YouTubeDownloadError, match="Video unavailable"):
        await YouTubeDownloader(str(tmp_path)).download(URL)


async def test_download_fails_when_reported_file_is_missing_or_empty(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    empty = tmp_path / "empty.mp3"
    empty.write_bytes(b"")
    _patch_ydl(monkeypatch, result_path=empty)

    with pytest.raises(YouTubeDownloadError, match="bulunamadı"):
        await YouTubeDownloader(str(tmp_path)).download(URL)


async def test_timeout_raises_timeout_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_ydl(monkeypatch, sleep_sec=0.3)

    with pytest.raises(asyncio.TimeoutError):
        await YouTubeDownloader(str(tmp_path), timeout_sec=0.05).download(URL)


async def test_invalid_url_never_invokes_ydl(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls = _patch_ydl(monkeypatch)

    with pytest.raises(ValueError):
        await YouTubeDownloader(str(tmp_path)).download("https://evil.example/x")

    assert calls == []
