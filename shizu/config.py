import os
from dotenv import load_dotenv

load_dotenv()

API_ID = int(os.environ["API_ID"])
API_HASH = os.environ["API_HASH"]
BOT_TOKEN = os.environ["BOT_TOKEN"]
SESSION_STRING = os.environ["SESSION_STRING"]
OWNER_IDS = {int(x) for x in os.getenv("OWNER_IDS", "").split(",") if x.strip()}
AD_EVERY = int(os.getenv("AD_EVERY", "3"))
BOT_NAME = os.getenv("BOT_NAME", "Shizu")
TAGLINE = os.getenv("TAGLINE", "Crafted to be heard. Built to be felt.")
MAX_DURATION = int(os.getenv("MAX_DURATION_MIN", "20")) * 60
DB_PATH = os.getenv("DB_PATH", "shizu.db")
DOWNLOAD_DIR = "downloads"
AD_MEDIA_DIR = os.getenv("AD_MEDIA_DIR", "media/ads")
FONT_PATH = os.getenv("FONT_PATH", "")
# Low-memory friendly knobs (good for tiny free hosts)
MAX_STREAMS = int(os.getenv("MAX_STREAMS", "5"))          # concurrent voice chats
AUDIO_QUALITY = os.getenv("AUDIO_QUALITY", "LOW").upper()  # LOW | MEDIUM | HIGH
COOKIES_FILE = os.getenv("COOKIES_FILE", "")               # yt-dlp cookies.txt (avoids YouTube bot checks)
PROXY = os.getenv("PROXY", "")                             # optional proxy for yt-dlp only

os.makedirs(DOWNLOAD_DIR, exist_ok=True)
os.makedirs(AD_MEDIA_DIR, exist_ok=True)

# Video (/vplay) is much heavier than audio: keep these low on small machines
VIDEO_QUALITY = os.getenv("VIDEO_QUALITY", "360").strip()      # 360 | 480 | 720
MAX_VIDEO_STREAMS = int(os.getenv("MAX_VIDEO_STREAMS", "2"))   # concurrent video chats
