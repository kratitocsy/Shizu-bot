"""Minimal receive test: python -m shizu.pingtest   (stop the main bot first!)"""
import asyncio
import logging

from pyrogram import Client, filters, idle
from pyrogram.types import Message

from .config import API_HASH, API_ID, BOT_TOKEN

logging.basicConfig(level=logging.INFO)
app = Client("pingtest", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN, in_memory=True)


@app.on_message()
async def echo(_, m: Message):
    print("GOT MESSAGE:", m.chat.id, repr(m.text))
    await m.reply_text(f"pong: {m.text}")


async def main():
    await app.start()
    me = await app.get_me()
    print(f"pingtest running as @{me.username}. Send it any message now.")
    await idle()

asyncio.run(main())
