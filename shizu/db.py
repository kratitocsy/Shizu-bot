import os

import aiosqlite

from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS ads (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  sponsor TEXT DEFAULT '',          -- shown on the card ("Sponsored by ...")
  media TEXT NOT NULL,              -- local path or direct URL of the audio ad
  image TEXT,                       -- optional banner image URL for the card
  button_text TEXT, button_url TEXT,
  duration INTEGER DEFAULT 15,
  active INTEGER DEFAULT 1,
  plays INTEGER DEFAULT 0
);
"""


async def init():
    os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(SCHEMA)
        await db.commit()


async def add_ad(title, sponsor, media, duration, image=None, button_text=None, button_url=None) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO ads(title,sponsor,media,duration,image,button_text,button_url) VALUES(?,?,?,?,?,?,?)",
            (title, sponsor, media, duration, image, button_text, button_url),
        )
        await db.commit()
        return cur.lastrowid


async def list_ads():
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        return [dict(r) for r in await db.execute_fetchall("SELECT * FROM ads ORDER BY id")]


async def next_ad():
    """Least-played active ad -> fair rotation."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        rows = await db.execute_fetchall("SELECT * FROM ads WHERE active=1 ORDER BY plays, id LIMIT 1")
        if not rows:
            return None
        await db.execute("UPDATE ads SET plays=plays+1 WHERE id=?", (rows[0]["id"],))
        await db.commit()
        return dict(rows[0])


async def set_active(ad_id: int, active: bool) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("UPDATE ads SET active=? WHERE id=?", (int(active), ad_id))
        await db.commit()
        return cur.rowcount > 0


async def delete_ad(ad_id: int) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("DELETE FROM ads WHERE id=?", (ad_id,))
        await db.commit()
        return cur.rowcount > 0
