import asyncio
import os
from dataclasses import dataclass, field

import yt_dlp

from .config import COOKIES_FILE, DOWNLOAD_DIR, PROXY, VIDEO_QUALITY


@dataclass
class Track:
    title: str
    artist: str
    duration: int
    page_url: str
    thumb: str | None = None
    album: str = "Single"
    year: str = ""
    requested_by: str = ""
    is_ad: bool = False
    video: bool = False
    ad_id: int | None = None
    stream_url: str | None = None  # direct URL / local path (for ads)
    extra: dict = field(default_factory=dict)


def fmt_time(sec: int) -> str:
    m, s = divmod(int(sec), 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


_BASE = {"quiet": True, "no_warnings": True, "noplaylist": True}
if COOKIES_FILE:
    _BASE["cookiefile"] = COOKIES_FILE
if PROXY:
    _BASE["proxy"] = PROXY


def _fmt(video: bool) -> str:
    if not video:
        return "bestaudio/best"
    h = VIDEO_QUALITY if VIDEO_QUALITY.isdigit() else "360"
    # one combined audio+video URL (ffmpeg reads a single input) capped at the chosen height
    return f"best[height<={h}][vcodec!=none][acodec!=none]/best[height<={h}]/best"


def _search(query: str, video: bool = False) -> Track | None:
    q = query if query.startswith("http") else f"ytsearch1:{query}"
    with yt_dlp.YoutubeDL({**_BASE, "format": _fmt(video)}) as ydl:
        info = ydl.extract_info(q, download=False)
        if "entries" in info:
            info = info["entries"][0] if info["entries"] else None
    if not info:
        return None
    return Track(
        title=info.get("track") or info.get("title", "Unknown"),
        artist=info.get("artist") or info.get("uploader") or info.get("channel") or "Unknown",
        duration=int(info.get("duration") or 0),
        page_url=info.get("webpage_url") or info["url"],
        thumb=info.get("thumbnail"),
        album=info.get("album") or "Single",
        year=str(info.get("release_year") or (info.get("upload_date") or "")[:4]),
        stream_url=info["url"],
        video=video,
    )


def _download(page_url: str) -> str:
    opts = {**_BASE, "format": "bestaudio[ext=m4a]/bestaudio/best",
            "outtmpl": os.path.join(DOWNLOAD_DIR, "%(id)s.%(ext)s")}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(page_url, download=True)
        return ydl.prepare_filename(info)


async def search(query: str, video: bool = False) -> Track | None:
    return await asyncio.to_thread(_search, query, video)


async def download(page_url: str) -> str:
    return await asyncio.to_thread(_download, page_url)


async def fresh_stream_url(track: Track) -> str:
    """YouTube stream URLs expire, so re-resolve right before playing."""
    if track.is_ad and track.stream_url:
        return track.stream_url
    t = await search(track.page_url, track.video)
    return t.stream_url if t else track.stream_url
