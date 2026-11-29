# Shizu — Telegram voice-chat music bot with ads

Streams songs into group voice chats with a "Now Streaming" card and buttons
(Pause · Skip · Save · Download · Stop). Plays an audio ad after every N songs.

## How it works
Two accounts: a **bot** (commands + buttons) and an **assistant user account**
(joins the voice chat via py-tgcalls — bots can't). Use a spare account for the assistant.

## Setup
1. Get `API_ID` / `API_HASH` at https://my.telegram.org and a bot token from @BotFather.
2. `cp .env.example .env` and fill it in.
3. Generate the assistant session: `python -m shizu.genstring` → put it in `SESSION_STRING`.
4. Run it:
   - Docker (recommended): `docker compose up -d --build`
   - or locally: `pip install -r requirements.txt` (needs `ffmpeg`), then `python -m shizu.main`

In a group: add the bot as **admin with "Invite users"**, start a voice chat, send `/play <song>`.

## Commands
Everyone: `/play` (audio), `/vplay` (video, `VIDEO_QUALITY` 360/480/720), `/queue`. Admins or the requester: `/pause` `/resume` `/skip` `/stop`.
Owners (`OWNER_IDS`): `/stats` shows active streams, queues and CPU/RAM. Reply to an audio file with
`/addad Title | Sponsor | Button text | https://link`, then `/ads`, `/adon <id>`, `/adoff <id>`, `/delad <id>`.

## Ads
Every `AD_EVERY` songs (only when another song is waiting) the least-played active ad plays,
with a "Sponsored" card and an optional link button. Ads can't be skipped; a broken ad is
skipped automatically so music never stalls. `AD_EVERY=0` turns ads off.

## Hosting notes
- Needs a host with a shell/Docker and `ffmpeg` (Oracle Always Free ARM, a VPS, or a PC). Script-only hosts won't work.
- Small hosts: keep `MAX_STREAMS` low (1–2 on 256 MB), `AUDIO_QUALITY=LOW`.
- If YouTube blocks the server IP, set `COOKIES_FILE` (cookies.txt) and/or `PROXY`.
- Streaming YouTube audio with ads in front may violate YouTube's terms; consider licensed music for a public bot.

## Library note
The bot uses `kurigram` (a maintained Pyrogram fork). `pyrofork` did not receive updates for bots on some setups, so do not swap it back.

## Status
Written and import/unit-checked offline (card rendering, ad rotation DB). Not yet run against live
Telegram — expect to fix small issues on first real run (py-tgcalls API versions move quickly).
