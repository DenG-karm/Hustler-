import asyncio
import sys
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

import structlog
import yt_dlp

logger = structlog.get_logger()

_ALLOWED_HOSTS = frozenset({"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"})

MediaKind = Literal["audio", "video"]


class YouTubeDownloadError(Exception):
    """yt-dlp indirmesi başarısız oldu."""


def validate_youtube_url(url: str) -> str:
    """Yalnızca https YouTube bağlantılarını kabul eder (rastgele host / seçenek enjeksiyonu engeli)."""
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in _ALLOWED_HOSTS:
        raise ValueError(f"Geçerli bir https YouTube URL'si gerekli: {url[:80]!r}")
    return url


def _build_ydl_opts(kind: MediaKind, out_template: str) -> dict[str, object]:
    opts: dict[str, object] = {
        "outtmpl": out_template,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "socket_timeout": 20,
    }
    if kind == "audio":
        opts["format"] = "bestaudio/best"
        opts["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3"}]
    else:
        opts["format"] = "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[height<=1080][ext=mp4]/bv*+ba/b"
        opts["merge_output_format"] = "mp4"
    return opts


def _candidate_paths(info: object, ydl: yt_dlp.YoutubeDL, kind: MediaKind) -> list[Path]:
    ext = ".mp3" if kind == "audio" else ".mp4"
    out: list[Path] = []
    if not isinstance(info, dict):
        return out
    req_dl = info.get("requested_downloads")
    if isinstance(req_dl, list):
        out.extend(
            Path(str(e.get("filepath") or e.get("filename")))
            for e in req_dl
            if isinstance(e, dict) and str(e.get("filepath") or e.get("filename") or "").strip()
        )
    prepared = str(ydl.prepare_filename(info) or "").strip()
    if prepared:
        out.extend([Path(prepared).with_suffix(ext), Path(prepared)])
    return out


def _resolve_downloaded_path(info: object, ydl: yt_dlp.YoutubeDL, kind: MediaKind) -> Path | None:
    for cand in _candidate_paths(info, ydl, kind):
        if cand.is_file() and cand.stat().st_size > 0:
            return cand
    return None


class YouTubeDownloader:
    """
    In-process yt-dlp YouTube indirici (PyInstaller sidecar içinde güvenilir çalışır).
    Asenkron döngüyü bloklamamak için `asyncio.to_thread` + `wait_for` ile çalıştırılır.
    """

    def __init__(self, download_dir: str = "downloads", timeout_sec: float = 300.0) -> None:
        self.download_dir = Path(download_dir)
        self.download_dir.mkdir(parents=True, exist_ok=True)
        self.timeout_sec = timeout_sec

    @staticmethod
    def build_args(url: str, kind: MediaKind, out_template: str) -> list[str]:
        args = [
            sys.executable, "-m", "yt_dlp",
            "--no-playlist", "--no-warnings", "--no-progress",
            "--no-simulate", "--print", "after_move:filepath",
            "-o", out_template,
        ]
        if kind == "audio":
            args += ["-f", "bestaudio/best", "-x", "--audio-format", "mp3"]
        else:
            args += ["-f", "bv*+ba/b", "-S", "res:1080,vcodec:h264,acodec:aac", "--merge-output-format", "mp4"]
        return [*args, "--", url]

    def _download_sync(self, url: str, kind: MediaKind) -> str:
        template = str(self.download_dir / "%(id)s.%(ext)s")
        opts = _build_ydl_opts(kind, template)
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True)
                path = _resolve_downloaded_path(info, ydl, kind)
        except Exception as exc:
            raise YouTubeDownloadError(f"yt-dlp hatası: {str(exc)[:300]}") from exc
        if path is None:
            raise YouTubeDownloadError("yt-dlp çıktı dosyası bulunamadı.")
        logger.info("youtube_download_ok", path=str(path), kind=kind, bytes=path.stat().st_size)
        return str(path)

    async def download(self, url: str, kind: MediaKind = "audio") -> str:
        validate_youtube_url(url)
        return await asyncio.wait_for(asyncio.to_thread(self._download_sync, url, kind), timeout=self.timeout_sec)
