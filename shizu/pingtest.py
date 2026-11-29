"""Minimal receive test: python -m shizu.pingtest   (stop the main bot first!)"""
import asyncio
import logging

from pyrogram import Client, filters, idle
from pyrogram.types import Message

from .config import API_HASH, API_ID, BOT_TOKEN

logging.basicConfig(level=logging.INFO)
app = Client("pingtest", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN, in_memory=True)


@app.on_raw_update(group=-5)
async def raw(_, update, users, chats):
    print("RAW UPDATE:", type(update).__name__)


@app.on_message()
async def echo(_, m: Message):
    print("GOT MESSAGE:", m.chat.id, repr(m.text))
    await m.reply_text(f"pong: {m.text}")


async def main():
    await app.start()
    me = await app.get_me()
    from pyrogram.raw.functions.updates import GetState
    st = await app.invoke(GetState())
    print(f"pingtest running as @{me.username}. server state pts={st.pts} seq={st.seq} date={st.date}")
    print("Send it any message now (in a private chat).")
    async def watch():
        while True:
            await asyncio.sleep(10)
            s2 = await app.invoke(GetState())
            print(f"[server pts={s2.pts} seq={s2.seq}]")
    asyncio.create_task(watch())
    await idle()

asyncio.run(main())
