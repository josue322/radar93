"""Optional Discord and Telegram webhook notifications for unknown/blocked device alerts."""

from __future__ import annotations

import httpx


async def send_discord_alert(
    webhook_url: str,
    *,
    title: str,
    description: str,
    color: int = 0x00FF55,
) -> tuple[bool, str]:
    """Post a rich embed notification to a configured Discord webhook."""
    if not webhook_url.startswith("https://"):
        return False, "Invalid Discord webhook URL"
    payload = {
        "username": "RADAR-93",
        "embeds": [
            {
                "title": title,
                "description": description,
                "color": color,
            }
        ],
    }
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(webhook_url, json=payload)
            if 200 <= resp.status_code < 300:
                return True, "Discord webhook sent"
            return False, f"Discord HTTP {resp.status_code}"
    except Exception as exc:
        return False, str(exc)


async def send_telegram_alert(
    bot_token: str,
    chat_id: str,
    *,
    text: str,
) -> tuple[bool, str]:
    """Send a Telegram bot message to a configured chat ID."""
    if not bot_token or not chat_id:
        return False, "Missing Telegram bot token or chat ID"
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(
                url,
                json={
                    "chat_id": chat_id,
                    "text": text,
                    "disable_web_page_preview": True,
                },
            )
            if 200 <= resp.status_code < 300:
                return True, "Telegram alert sent"
            return False, f"Telegram HTTP {resp.status_code}"
    except Exception as exc:
        return False, str(exc)
