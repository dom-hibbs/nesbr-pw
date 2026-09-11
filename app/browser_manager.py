"""Owns all Playwright browser state.

Each vendor domain gets its own persistent profile directory on disk, so a
login (cookies, session tokens) survives across app restarts. Two kinds of
context can exist for a domain, never at the same time (Chromium locks a
profile directory to one running process):

- a *headless* context, used for routine stock-checking in the background.
- a *headed* (visible) context, used only when a human needs to see the
  browser: logging in, or finishing a purchase once stock is found.
"""

import asyncio
import re
from pathlib import Path
from typing import Optional

from playwright.async_api import BrowserContext, Playwright, async_playwright

PROFILES_DIR = Path(__file__).resolve().parent.parent / "data" / "browser_profiles"

_playwright: Optional[Playwright] = None
_headless_contexts: dict[str, BrowserContext] = {}
_headed_contexts: dict[str, BrowserContext] = {}
_lock = asyncio.Lock()


def _profile_dir(domain: str) -> Path:
    safe = re.sub(r"[^a-zA-Z0-9.-]", "_", domain)
    path = PROFILES_DIR / safe
    path.mkdir(parents=True, exist_ok=True)
    return path


async def startup() -> None:
    global _playwright
    _playwright = await async_playwright().start()


async def shutdown() -> None:
    global _playwright
    for ctx in list(_headless_contexts.values()):
        await _safe_close(ctx)
    _headless_contexts.clear()
    for ctx in list(_headed_contexts.values()):
        await _safe_close(ctx)
    _headed_contexts.clear()
    if _playwright:
        await _playwright.stop()
        _playwright = None


async def _safe_close(ctx: BrowserContext) -> None:
    try:
        await ctx.close()
    except Exception:  # noqa: BLE001 - already closed (e.g. user closed the window by hand)
        pass


def _watch_for_manual_close(domain: str, ctx: BrowserContext) -> None:
    """If the person closes the actual browser window instead of clicking
    'I'm done' in the UI, stop tracking it so checking isn't stuck thinking
    a window is still open."""
    ctx.on("close", lambda _=None: _headed_contexts.pop(domain, None))


def status(domain: str) -> dict:
    return {
        "headless_active": domain in _headless_contexts,
        "headed_active": domain in _headed_contexts,
    }


async def _get_headless_context(domain: str) -> BrowserContext:
    async with _lock:
        ctx = _headless_contexts.get(domain)
        if ctx is not None:
            return ctx
        if domain in _headed_contexts:
            raise RuntimeError(
                f"A browser window is open for {domain} (login or checkout in progress) - "
                "close it to resume automatic checking"
            )
        ctx = await _playwright.chromium.launch_persistent_context(
            str(_profile_dir(domain)), headless=True
        )
        _headless_contexts[domain] = ctx
        return ctx


async def fetch_rendered_html(domain: str, url: str) -> str:
    ctx = await _get_headless_context(domain)
    page = await ctx.new_page()
    try:
        await page.goto(url, wait_until="networkidle", timeout=30000)
        return await page.content()
    finally:
        await page.close()


async def close_headless_context(domain: str) -> None:
    async with _lock:
        ctx = _headless_contexts.pop(domain, None)
    if ctx is not None:
        await _safe_close(ctx)


async def open_login_window(domain: str, url: str) -> None:
    """Pop a real, visible browser window so the person can log in by hand."""
    await close_headless_context(domain)
    async with _lock:
        if domain in _headed_contexts:
            return
        ctx = await _playwright.chromium.launch_persistent_context(
            str(_profile_dir(domain)), headless=False
        )
        _headed_contexts[domain] = ctx
        _watch_for_manual_close(domain, ctx)
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        await page.goto(url)


async def open_purchase_window(domain: str, url: str) -> None:
    """Bring up a visible, already-logged-in window on the product page so a
    human can finish the checkout themselves. Never clicks buy/add-to-cart -
    that step is always left to the person."""
    await close_headless_context(domain)
    async with _lock:
        ctx = _headed_contexts.get(domain)
        if ctx is None:
            ctx = await _playwright.chromium.launch_persistent_context(
                str(_profile_dir(domain)), headless=False
            )
            _headed_contexts[domain] = ctx
            _watch_for_manual_close(domain, ctx)
        page = await ctx.new_page()
        await page.goto(url)
        await page.bring_to_front()


async def close_headed_window(domain: str) -> None:
    async with _lock:
        ctx = _headed_contexts.pop(domain, None)
    if ctx is not None:
        await _safe_close(ctx)
