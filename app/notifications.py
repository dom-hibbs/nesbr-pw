"""Ways to get a human's attention. Every channel is best-effort: a failure
in one (e.g. no Discord webhook configured) must never stop the others."""

from typing import Optional

import httpx

from app import db


async def send_discord(message: str) -> Optional[str]:
    webhook_url = db.get_setting("discord_webhook_url")
    if not webhook_url:
        return None
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(webhook_url, json={"content": message})
            resp.raise_for_status()
        return None
    except Exception as exc:  # noqa: BLE001
        return f"Discord notification failed: {exc}"


def send_desktop(title: str, message: str) -> Optional[str]:
    try:
        from winotify import Notification, audio

        toast = Notification(
            app_id="Never Ending Stuff Buying Robot",
            title=title,
            msg=message,
            duration="long",
        )
        toast.set_audio(audio.LoopingAlarm2, loop=False)
        toast.show()
        return None
    except Exception as exc:  # noqa: BLE001
        return f"Desktop notification failed: {exc}"


async def notify_stock_found(watch: dict) -> list[str]:
    """Fire every configured channel. Returns a list of any error strings
    (empty list means everything that was configured succeeded)."""
    title = "Item back in stock!"
    message = (
        f"{watch['name']} looks available (want {watch['desired_quantity']}). "
        f"A browser window is opening at {watch['url']}"
    )
    errors = []
    desktop_err = send_desktop(title, message)
    if desktop_err:
        errors.append(desktop_err)
    discord_err = await send_discord(f"**{title}**\n{message}")
    if discord_err:
        errors.append(discord_err)
    return errors


async def send_test_notification() -> list[str]:
    errors = []
    desktop_err = send_desktop("Never Ending Stuff Buying Robot", "This is a test notification.")
    if desktop_err:
        errors.append(desktop_err)
    discord_err = await send_discord("Never Ending Stuff Buying Robot: this is a test notification.")
    if discord_err:
        errors.append(discord_err)
    return errors
