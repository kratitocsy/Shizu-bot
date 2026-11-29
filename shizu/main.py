import asyncio
import html
import logging
import os
import time

from pyrogram import Client, filters, idle
from pyrogram.enums import ChatMemberStatus, ParseMode
from pyrogram.types import Message, CallbackQuery
from pytgcalls import PyTgCalls

from . import db, ytdl
from .config import (AD_EVERY, AD_MEDIA_DIR, API_HASH, API_ID, BOT_NAME, BOT_TOKEN, MAX_DURATION,
                     MAX_STREAMS, OWNER_IDS, SESSION_STRING)
from .player import Busy, Player

# py-tgcalls grabs the current event loop when it is created, so create ONE loop up front
# and run everything on it (asyncio.run() would make a second, different loop).
loop = asyncio.new_event_loop()
asyncio.set_event_loop(loop)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("shizu")

bot = Client("shizu_bot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN, parse_mode=ParseMode.HTML, in_memory=True)
assistant = Client("shizu_assistant", api_id=API_ID, api_hash=API_HASH, session_string=SESSION_STRING, parse_mode=ParseMode.HTML)
call = PyTgCalls(assistant)
player = Player(bot, call)
assistant_id = 0
STARTED = time.time()
GROUPS = filters.group


# ---------- debug: log every message the bot receives ----------
@bot.on_message(group=-1)
async def _log_incoming(_, m: Message):
    who = m.from_user.id if m.from_user else None
    log.info("incoming chat=%s(%s) from=%s text=%r", m.chat.id, m.chat.type.name, who, (m.text or m.caption or "")[:60])
    m.continue_propagation()


# ---------- helpers ----------
async def is_admin(chat_id: int, user_id: int) -> bool:
    if user_id in OWNER_IDS:
        return True
    try:
        m = await bot.get_chat_member(chat_id, user_id)
        return m.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
    except Exception:
        return False


async def can_control(chat_id: int, user_id: int) -> bool:
    cur = player.st(chat_id).current
    return await is_admin(chat_id, user_id) or (cur is not None and cur.extra.get("uid") == user_id)


async def ensure_assistant(chat_id: int) -> bool:
    """Make sure the assistant account is a member of the chat."""
    try:
        await bot.get_chat_member(chat_id, assistant_id)
        return True
    except Exception:
        pass
    try:
        link = await bot.export_chat_invite_link(chat_id)
        await assistant.join_chat(link)
        return True
    except Exception:
        return False


# ---------- user commands ----------
@bot.on_message(filters.command(["start", "help"]))
async def start(_, m: Message):
    await m.reply_text(
        f"<b>{BOT_NAME}</b> — music for your voice chats.\n\n"
        "Add me to a group, make me <b>admin</b> (with <i>invite users</i>), start a voice chat, then:\n"
        "/play <i>song name or link</i> · /vplay <i>video</i>\n/pause · /resume · /skip · /stop · /queue\n\n"
        + ("Owner: /addad /ads /adon /adoff /delad /stats" if m.from_user and m.from_user.id in OWNER_IDS else ""))


@bot.on_message(filters.command("play") & GROUPS)
async def play(_, m: Message):
    await _play(m, video=False)


@bot.on_message(filters.command("vplay") & GROUPS)
async def vplay(_, m: Message):
    await _play(m, video=True)


async def _play(m: Message, video: bool):
    cmd = "vplay" if video else "play"
    query = " ".join(m.command[1:]).strip()
    if not query and m.reply_to_message:
        query = (m.reply_to_message.text or "").strip()
    if not query:
        return await m.reply_text(f"Usage: /{cmd} <song or video name, or a link>")
    status = await m.reply_text("🔎 Searching…")
    if not await ensure_assistant(m.chat.id):
        return await status.edit_text(
            "I couldn't add my assistant account. Make me admin with <b>Invite users</b>, "
            "or add the assistant manually.")
    try:
        track = await ytdl.search(query, video)
    except Exception as e:
        log.exception("search failed")
        return await status.edit_text(f"Couldn't fetch that: {html.escape(str(e).splitlines()[0][:180])}")
    if not track:
        return await status.edit_text("Nothing found.")
    if track.duration and track.duration > MAX_DURATION:
        return await status.edit_text(f"Too long (max {MAX_DURATION // 60} min).")
    track.requested_by = m.from_user.first_name if m.from_user else "Anonymous"
    track.extra["uid"] = m.from_user.id if m.from_user else 0
    try:
        pos = await player.add(m.chat.id, track)
    except Busy as e:
        why = "too many video chats right now" if e.args else "too many chats right now"
        return await status.edit_text(f"I'm busy: {why}. Try again in a bit.")
    except Exception as e:
        if type(e).__name__ in ("NoActiveGroupCall", "GroupCallNotFound"):
            return await status.edit_text("Start a voice chat in this group first, then try again.")
        log.exception("play command failed")
        return await status.edit_text(f"Error: {type(e).__name__}: {html.escape(str(e)[:200])}")
    if pos:
        await status.edit_text(f"✅ Queued #{pos}: <b>{html.escape(track.title)}</b>")
    else:
        await status.delete()


def admin_cmd(fn):
    async def wrap(_, m: Message):
        uid = m.from_user.id if m.from_user else 0
        if not await can_control(m.chat.id, uid):
            return await m.reply_text("Only admins (or the requester) can do that.")
        await fn(m)
    return wrap


@bot.on_message(filters.command("pause") & GROUPS)
@admin_cmd
async def _pause(m):
    await m.reply_text("⏸ Paused." if await player.pause(m.chat.id) else "Nothing playing.")


@bot.on_message(filters.command("resume") & GROUPS)
@admin_cmd
async def _resume(m):
    await m.reply_text("▶️ Resumed." if await player.resume(m.chat.id) else "Not paused.")


@bot.on_message(filters.command("skip") & GROUPS)
@admin_cmd
async def _skip(m):
    await player.skip(m.chat.id)


@bot.on_message(filters.command(["stop", "end"]) & GROUPS)
@admin_cmd
async def _stop(m):
    await player.stop(m.chat.id)
    await m.reply_text("⏹ Stopped.")


@bot.on_message(filters.command("queue") & GROUPS)
async def queue(_, m: Message):
    s = player.st(m.chat.id)
    if not s.current:
        return await m.reply_text("Queue is empty.")
    lines = [f"▶️ <b>{html.escape(s.current.title)}</b>"]
    lines += [f"{i}. {html.escape(t.title)}" for i, t in enumerate(s.queue[:10], 1)]
    await m.reply_text("\n".join(lines))


# ---------- inline buttons ----------
@bot.on_callback_query(filters.regex(r"^ctl:"))
async def buttons(_, q: CallbackQuery):
    action, chat_id, uid = q.data.split(":")[1], q.message.chat.id, q.from_user.id
    s = player.st(chat_id)
    if not s.current or s.current.is_ad:
        return await q.answer("Nothing to control right now.", show_alert=False)

    if action in ("pp", "skip", "stop"):
        if not await can_control(chat_id, uid):
            return await q.answer("Admins or the requester only.", show_alert=True)
        if action == "pp":
            await (player.resume if s.paused else player.pause)(chat_id)
        elif action == "skip":
            await player.skip(chat_id)
        else:
            await player.stop(chat_id)
        return await q.answer()

    # save / download: grab the audio file and send it
    track = s.current
    if track.duration > 15 * 60:
        return await q.answer("Too long to download.", show_alert=True)
    await q.answer("Preparing…")
    path = None
    try:
        path = await ytdl.download(track.page_url)
        target = uid if action == "save" else chat_id
        await bot.send_audio(target, path, title=track.title, performer=track.artist,
                             duration=track.duration, caption=f"via {BOT_NAME}")
    except Exception:
        if action == "save":
            await q.answer("Start me in private chat first, then press Save again.", show_alert=True)
    finally:
        if path and os.path.exists(path):
            os.remove(path)  # keep disk usage tiny on small hosts


# ---------- owner: ads ----------
owner = filters.user(list(OWNER_IDS)) if OWNER_IDS else filters.user([0])


@bot.on_message(filters.command("addad") & owner)
async def addad(_, m: Message):
    """Reply to an audio/voice message:  /addad Title | Sponsor | Button text | https://link"""
    src = m.reply_to_message
    media = src and (src.audio or src.voice)
    if not media:
        return await m.reply_text(
            "Reply to an audio file with:\n<code>/addad Title | Sponsor | Button text | https://link</code>\n"
            "(Sponsor, button text and link are optional.)")
    parts = [p.strip() for p in m.text.split(maxsplit=1)[1].split("|")] if len(m.command) > 1 else []
    title = parts[0] if parts else "Ad"
    sponsor = parts[1] if len(parts) > 1 else ""
    btn_text = parts[2] if len(parts) > 2 else None
    btn_url = parts[3] if len(parts) > 3 else None
    path = await src.download(file_name=os.path.join(AD_MEDIA_DIR, f"{media.file_unique_id}"))
    ad_id = await db.add_ad(title, sponsor, os.path.abspath(path), media.duration or 15,
                            button_text=btn_text, button_url=btn_url)
    await m.reply_text(f"✅ Ad #{ad_id} added. It plays after every {AD_EVERY} songs." if AD_EVERY
                       else f"✅ Ad #{ad_id} added, but AD_EVERY=0 so ads are disabled.")


@bot.on_message(filters.command("ads") & owner)
async def ads(_, m: Message):
    rows = await db.list_ads()
    if not rows:
        return await m.reply_text("No ads yet. Use /addad.")
    await m.reply_text("\n".join(
        f"#{a['id']} {'🟢' if a['active'] else '⚪️'} <b>{html.escape(a['title'])}</b> — {a['plays']} plays"
        for a in rows))


@bot.on_message(filters.command("stats") & owner)
async def stats(_, m: Message):
    active = [(cid, s) for cid, s in player.chats.items() if s.current]
    queued = sum(len(s.queue) for s in player.chats.values())
    up = int(time.time() - STARTED)
    lines = [f"<b>{BOT_NAME} stats</b>",
             f"Uptime: {up // 3600}h {up % 3600 // 60}m",
             f"Streaming now: <b>{len(active)}</b> / {MAX_STREAMS} max",
             f"Songs waiting in queues: {queued}",
             f"Ads: {sum(1 for a in await db.list_ads() if a['active'])} active"
             + (f" (one every {AD_EVERY} songs)" if AD_EVERY else " (ads off)")]
    try:
        import psutil
        me = psutil.Process()
        ff = sum(1 for c in me.children(recursive=True) if "ffmpeg" in c.name().lower())
        lines += [f"Bot memory: {me.memory_info().rss / 1e6:.0f} MB | ffmpeg processes: {ff}",
                  f"System CPU: {psutil.cpu_percent(interval=0.5):.0f}% | RAM used: {psutil.virtual_memory().percent:.0f}%"]
    except ImportError:
        lines.append("(run `pip install psutil` for CPU/RAM numbers)")
    if active:
        lines.append("\n<b>Playing:</b>")
        for cid, s in active[:10]:
            try:
                name = (await bot.get_chat(cid)).title or str(cid)
            except Exception:
                name = str(cid)
            lines.append(f"• {html.escape(name)}: {html.escape(s.current.title[:40])}")
    await m.reply_text("\n".join(lines))


def _ad_id(m: Message):
    return int(m.command[1]) if len(m.command) > 1 and m.command[1].isdigit() else None


@bot.on_message(filters.command(["adon", "adoff", "delad"]) & owner)
async def ad_toggle(_, m: Message):
    ad_id = _ad_id(m)
    if ad_id is None:
        return await m.reply_text(f"Usage: /{m.command[0]} <ad id>")
    cmd = m.command[0]
    ok = await (db.delete_ad(ad_id) if cmd == "delad" else db.set_active(ad_id, cmd == "adon"))
    await m.reply_text("Done." if ok else "No such ad.")


# ---------- boot ----------
async def main():
    global assistant_id
    await db.init()
    await bot.start()
    await assistant.start()
    await call.start()
    assistant_id = (await assistant.get_me()).id
    me = await bot.get_me()
    print(f"{BOT_NAME} is up. bot=@{me.username} (id {me.id}) assistant={assistant_id}")
    for uid in OWNER_IDS:  # proves the token works and tells you which bot this is
        try:
            await bot.send_message(uid, f"✅ @{me.username} is online. Send /start to test.")
            print(f"startup DM sent to owner {uid}")
        except Exception as e:
            print(f"startup DM to owner {uid} failed: {type(e).__name__}: {e}")
    await idle()
    await bot.stop()

if __name__ == "__main__":
    loop.run_until_complete(main())
