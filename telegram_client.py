import httpx

from config import TELEGRAM_BOT_TOKEN

API_BASE = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"


def send_message(chat_id, text: str) -> dict:
    with httpx.Client(timeout=15) as client:
        resp = client.post(f"{API_BASE}/sendMessage", json={"chat_id": chat_id, "text": text})
        resp.raise_for_status()
        return resp.json()


def set_webhook(url: str) -> dict:
    """One-time call after you deploy, so Telegram knows where to POST updates."""
    with httpx.Client(timeout=15) as client:
        resp = client.post(f"{API_BASE}/setWebhook", json={"url": url})
        resp.raise_for_status()
        return resp.json()


def get_webhook_info() -> dict:
    with httpx.Client(timeout=15) as client:
        resp = client.get(f"{API_BASE}/getWebhookInfo")
        resp.raise_for_status()
        return resp.json()
