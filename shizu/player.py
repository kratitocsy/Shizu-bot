import asyncio
import html
import logging
from dataclasses import dataclass, field

from pyrogram import Client
from pyrogram.types import InlineKeyboardButton as Btn, InlineKeyboardMarkup as Markup
from pytgcalls import PyTgCalls, filters
from pytgcalls.types import AudioQuality, MediaStream, VideoQuality

from . import db
from .card import make_card
from .config import (AD_EVERY, AUDIO_QUALITY, BOT_NAME, MAX_STREAMS, MAX_VIDEO_STREAMS, TAGLINE,
                     VIDEO_QUALITY)
from .ytdl import Track, fmt_time, fresh_stream_urls

log = logging.getLogger("shizu.player")
QUALITY = getattr(AudioQuality, AUDIO_QUALITY, AudioQuality.LOW)
VQUALITY = {"360": VideoQuality.SD_360p, "480": VideoQuality.SD_480p, "720": VideoQuality.HD_720p}.get(
    VIDEO_QUALITY, VideoQuality.SD_360p)


class Busy(Exception):
    pass


@dataclass
class ChatState:
    queue: list[Track] = field(default_factory=list)
    current: Track | None = None
    paused: bool = False
    since_ad: int = 0
    msg: object = None
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class Player:
    def __init__(self, bot: Client, call: PyTgCalls):
        self.bot, self.call = bot, call
        self.chats: dict[int, ChatState] = {}
        call.on_update(filters.stream_end())(self._on_end)

    def st(self, chat_id: int) -> ChatState:
        return self.chats.setdefault(chat_id, ChatState())

    def active_count(self) -> int:
        return sum(1 for s in self.chats.values() if s.current)

    def video_count(self, skip: int | None = None) -> int:
        return sum(1 for cid, s in self.chats.items() if s.current and s.current.video and cid != skip)

    # ---------- public API ----------
    async def add(self, chat_id: int, track: Track) -> int:
        """Returns queue position (0 = playing now)."""
        s = self.st(chat_id)
        async with s.lock:
            if s.current is not None and not await self._alive(chat_id):
                log.warning("state said playing but chat %s is not in a call; resetting", chat_id)
                s.current, s.paused = None, False
                await self._drop_msg(s)
            if s.current is None:
                if self.active_count() >= MAX_STREAMS:
                    raise Busy
                if track.video and self.video_count() >= MAX_VIDEO_STREAMS:
                    raise Busy("video")
                s.queue.append(track)
                await self._advance(chat_id)
                return 0
            s.queue.append(track)
            return len(s.queue)

    async def pause(self, chat_id: int) -> bool:
        s = self.st(chat_id)
        if not s.current or s.paused:
            return False
        await self.call.pause(chat_id)
        s.paused = True
        await self._refresh_buttons(chat_id)
        return True

    async def resume(self, chat_id: int) -> bool:
        s = self.st(chat_id)
        if not s.current or not s.paused:
            return False
        await self.call.resume(chat_id)
        s.paused = False
        await self._refresh_buttons(chat_id)
        return True

    async def skip(self, chat_id: int) -> bool:
        s = self.st(chat_id)
        if not s.current:
            return False
        async with s.lock:
            await self._advance(chat_id)
        return True

    async def stop(self, chat_id: int):
        s = self.st(chat_id)
        async with s.lock:
            s.queue.clear()
            s.current, s.paused, s.since_ad = None, False, 0
            await self._drop_msg(s)
            try:
                await self.call.leave_call(chat_id)
            except Exception:
                pass

    # ---------- internals ----------
    async def _alive(self, chat_id: int) -> bool:
        try:
            await self.call.time(chat_id)
            return True
        except Exception:
            return False

    async def _on_end(self, _, update):
        log.info("stream ended in chat %s", update.chat_id)
        s = self.st(update.chat_id)
        try:
            async with s.lock:
                await self._advance(update.chat_id)
        except Exception:
            log.exception("advance after stream end failed")

    async def _pick_next(self, s: ChatState) -> Track | None:
        # An ad is due after every AD_EVERY songs, only if another song is waiting.
        if AD_EVERY > 0 and s.since_ad >= AD_EVERY and s.queue:
            ad = await db.next_ad()
            if ad:
                s.since_ad = 0
                return Track(
                    title=ad["title"], artist=ad["sponsor"] or "Sponsored", duration=ad["duration"],
                    page_url=ad["media"], thumb=ad["image"], album="Sponsored", year="Ad",
                    is_ad=True, ad_id=ad["id"], stream_url=ad["media"],
                    extra={"button_text": ad["button_text"], "button_url": ad["button_url"]},
                )
        if s.queue:
            s.since_ad += 1
            return s.queue.pop(0)
        return None

    async def _advance(self, chat_id: int):
        """Caller must hold the chat lock."""
        s = self.st(chat_id)
        while True:
            track = await self._pick_next(s)
            if track is None:
                s.current, s.paused, s.since_ad = None, False, 0
                await self._drop_msg(s)
                try:
                    await self.call.leave_call(chat_id)
                except Exception:
                    pass
                return
            try:
                url, audio_url = await fresh_stream_urls(track)
                await self.call.play(
                    chat_id,
                    MediaStream(
                        url, audio_parameters=QUALITY, video_parameters=VQUALITY,
                        audio_path=audio_url,
                        video_flags=MediaStream.Flags.AUTO_DETECT if track.video else MediaStream.Flags.IGNORE,
                        ffmpeg_parameters="-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5"
                        if url.startswith("http") else None,
                    ),
                )
            except Exception as e:
                name = type(e).__name__
                log.exception("play failed for %r", track.title)
                if track.is_ad:
                    continue  # a broken ad must never block music
                if s.current is None and name in ("NoActiveGroupCall", "GroupCallNotFound"):
                    s.queue.clear()
                    raise
                await self.bot.send_message(chat_id, f"⚠️ Couldn't play <b>{html.escape(track.title)}</b>: {name}: {html.escape(str(e)[:200])}")
                continue
            s.current, s.paused = track, False
            log.info("now playing in %s: %s", chat_id, track.title)
            await self._send_card(chat_id, s)
            return

    def _markup(self, s: ChatState) -> Markup:
        t = s.current
        if t.is_ad:
            rows = []
            if t.extra.get("button_url"):
                rows.append([Btn(t.extra.get("button_text") or "Learn more", url=t.extra["button_url"])])
            return Markup(rows) if rows else None
        return Markup([
            [Btn("Resume" if s.paused else "Pause", callback_data="ctl:pp"),
             Btn("Skip", callback_data="ctl:skip"), Btn("Save", callback_data="ctl:save")],
            [Btn("Download", callback_data="ctl:dl"), Btn("Stop", callback_data="ctl:stop")],
        ])

    async def _send_card(self, chat_id: int, s: ChatState):
        t = s.current
        await self._drop_msg(s)
        head = "Sponsored" if t.is_ad else ("Now Streaming · Video" if t.video else "Now Streaming")
        cap = (f"<b>{head}</b>\n<b>{html.escape(t.title)} : {fmt_time(t.duration)}</b>\n"
               f"╰ <i>{html.escape(t.requested_by or t.artist)}</i>\n\n"
               f"{html.escape(TAGLINE)}")
        try:
            card = await make_card(t.title, t.artist, t.album, t.year, t.thumb,
                                   sponsored=f"{BOT_NAME} · Ad" if t.is_ad else None)
            s.msg = await self.bot.send_photo(chat_id, card, caption=cap, reply_markup=self._markup(s))
        except Exception:
            s.msg = await self.bot.send_message(chat_id, cap, reply_markup=self._markup(s))

    async def _refresh_buttons(self, chat_id: int):
        s = self.st(chat_id)
        if s.msg and s.current:
            try:
                await s.msg.edit_reply_markup(self._markup(s))
            except Exception:
                pass

    async def _drop_msg(self, s: ChatState):
        if s.msg:
            try:
                await s.msg.delete()
            except Exception:
                pass
            s.msg = None
