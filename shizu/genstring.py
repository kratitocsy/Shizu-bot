"""Run once: python -m shizu.genstring  -> prints SESSION_STRING for the assistant account."""
import asyncio, os
from pyrogram import Client
from dotenv import load_dotenv

load_dotenv()


async def main():
    async with Client("gen", api_id=int(os.environ["API_ID"]), api_hash=os.environ["API_HASH"], in_memory=True) as app:
        print("\nSESSION_STRING=" + await app.export_session_string())

asyncio.run(main())
