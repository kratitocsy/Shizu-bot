"""python -m shizu.fixbot  -> shows webhook status for your bot token and removes any webhook.
The token is read from .env and only sent to api.telegram.org."""
import httpx

from .config import BOT_TOKEN

base = f"https://api.telegram.org/bot{BOT_TOKEN}"
with httpx.Client(timeout=20) as c:
    me = c.get(f"{base}/getMe").json()
    print("getMe:", {k: me.get("result", {}).get(k) for k in ("username", "id")} if me.get("ok") else me)
    wh = c.get(f"{base}/getWebhookInfo").json().get("result", {})
    print("webhook url:", repr(wh.get("url")), "| pending updates:", wh.get("pending_update_count"),
          "| last error:", wh.get("last_error_message"))
    r = c.get(f"{base}/deleteWebhook", params={"drop_pending_updates": "false"}).json()
    print("deleteWebhook:", r.get("description") or r)
