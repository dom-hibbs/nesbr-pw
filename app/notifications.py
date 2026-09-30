"""Ways to get a human's attention. Every channel is best-effort: a failure
in one (e.g. no Discord webhook configured) must never stop the others."""

import shutil
import subprocess
import sys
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
        if sys.platform == "win32":
            _send_desktop_windows(title, message)
        elif sys.platform == "darwin":
            _send_desktop_macos(title, message)
        else:
            _send_desktop_linux(title, message)
        return None
    except Exception as exc:  # noqa: BLE001
        return f"Desktop notification failed: {exc}"


def _send_desktop_windows(title: str, message: str) -> None:
    from winotify import Notification, audio

    toast = Notification(
        app_id="Never Ending Stuff Buying Robot",
        title=title,
        msg=message,
        duration="long",
    )
    toast.set_audio(audio.LoopingAlarm2, loop=False)
    toast.show()


def _send_desktop_macos(title: str, message: str) -> None:
    # osascript ships with macOS, so no extra package/permission beyond the
    # one-time "allow notifications" prompt the OS shows the first time.
    def _escape(text: str) -> str:
        return text.replace("\\", "\\\\").replace('"', '\\"')

    script = (
        f'display notification "{_escape(message)}" '
        f'with title "{_escape(title)}" sound name "Glass"'
    )
    subprocess.run(["osascript", "-e", script], check=True, capture_output=True)


def _send_desktop_linux(title: str, message: str) -> None:
    if shutil.which("notify-send") is None:
        raise RuntimeError(
            "notify-send not found - install libnotify (e.g. 'apt install "
            "libnotify-bin'), or rely on Discord alerts instead"
        )
    subprocess.run(["notify-send", title, message], check=True, capture_output=True)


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
