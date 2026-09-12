"""Owns all Playwright browser state.

Each vendor domain gets its own persistent profile directory on disk, so a
login (cookies, session tokens) survives across app restarts. Two kinds of
context can exist for a domain, never at the same time (the browser locks a
profile directory to one running process):

- a *check* context - a real, VISIBLE Firefox window (never headless) used
  for routine stock-checking, so a person can watch it work and notice
  anything odd (a CAPTCHA, a block page, ...). It reuses a single tab across
  checks rather than opening a new one each time.
- a *headed* context - also visible, used only when a human needs to drive
  the browser directly: logging in, or finishing a purchase once stock is
  found.
"""

import asyncio
import random
import re
from pathlib import Path
from typing import Optional

from playwright.async_api import BrowserContext, Page, Playwright, async_playwright
from playwright_stealth import Stealth

PROFILES_DIR = Path(__file__).resolve().parent.parent / "data" / "browser_profiles"

# playwright-stealth's defaults are tuned for Chromium: several evasions
# (window.chrome.*, navigator.userAgentData, Sec-CH-UA client hints, WebGL
# vendor spoofed to a Chromium/ANGLE-style string) fake APIs real Firefox
# never has at all. Injecting those into Firefox would be a more obvious
# giveaway than leaving them off, so they're disabled here - only the
# evasions that are genuinely browser-agnostic (navigator.webdriver above
# all) stay on.
_stealth = Stealth(
    chrome_app=False,
    chrome_csi=False,
    chrome_load_times=False,
    chrome_runtime=False,
    navigator_user_agent_data=False,
    sec_ch_ua=False,
    navigator_vendor=False,
    webgl_vendor=False,
)
_playwright: Optional[Playwright] = None
_check_contexts: dict[str, BrowserContext] = {}
_check_pages: dict[str, Page] = {}
_headed_contexts: dict[str, BrowserContext] = {}
_lock = asyncio.Lock()


def _profile_dir(domain: str) -> Path:
    safe = re.sub(r"[^a-zA-Z0-9.-]", "_", domain)
    path = PROFILES_DIR / safe
    path.mkdir(parents=True, exist_ok=True)
    return path


async def _launch_visible_context(domain: str) -> BrowserContext:
    """A visible Firefox window with the navigator.webdriver flag and the
    other common automation fingerprints (playwright-stealth's evasions)
    suppressed, so it looks and behaves like Firefox does when a person
    installs and opens it themselves."""
    ctx = await _playwright.firefox.launch_persistent_context(
        str(_profile_dir(domain)),
        headless=False,
    )
    # Applied once per context - Playwright's add_init_script (which this
    # calls under the hood) covers every page in the context, current and
    # future, so every tab we open later inherits it automatically.
    await _stealth.apply_stealth_async(ctx)
    return ctx


async def startup() -> None:
    global _playwright
    _playwright = await async_playwright().start()


async def shutdown() -> None:
    global _playwright
    for ctx in list(_check_contexts.values()):
        await _safe_close(ctx)
    _check_contexts.clear()
    _check_pages.clear()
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


def _watch_for_check_window_close(domain: str, ctx: BrowserContext) -> None:
    """If the person closes the check window by hand, forget this context (and
    its page) so the next check relaunches a fresh one instead of trying to
    reuse one that's already gone."""
    def _cleanup(_=None):
        _check_contexts.pop(domain, None)
        _check_pages.pop(domain, None)
    ctx.on("close", _cleanup)


def status(domain: str) -> dict:
    return {
        "check_window_active": domain in _check_contexts,
        "headed_active": domain in _headed_contexts,
    }


async def _get_check_context(domain: str) -> BrowserContext:
    async with _lock:
        ctx = _check_contexts.get(domain)
        if ctx is not None:
            return ctx
        if domain in _headed_contexts:
            raise RuntimeError(
                f"A browser window is open for {domain} (login or checkout in progress) - "
                "close it to resume automatic checking"
            )
        ctx = await _launch_visible_context(domain)
        _watch_for_check_window_close(domain, ctx)
        _check_contexts[domain] = ctx
        return ctx


async def _get_check_page(domain: str) -> Page:
    ctx = await _get_check_context(domain)
    page = _check_pages.get(domain)
    if page is None or page.is_closed():
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        _check_pages[domain] = page
    return page


async def _humanize(page: Page) -> None:
    """Small random pauses and mouse movement after a check's page load, so
    routine checks don't look like a script hitting the page at
    machine-precise timing with no on-page activity."""
    await page.wait_for_timeout(random.randint(400, 1400))
    vp = page.viewport_size or {"width": 1280, "height": 800}
    for _ in range(random.randint(2, 4)):
        x = random.uniform(0, vp["width"])
        y = random.uniform(0, vp["height"])
        await page.mouse.move(x, y, steps=random.randint(5, 25))
        await page.wait_for_timeout(random.randint(150, 500))
    if random.random() < 0.5:
        await page.mouse.wheel(0, random.uniform(150, 500))
        await page.wait_for_timeout(random.randint(200, 700))


async def fetch_rendered_html(domain: str, url: str) -> str:
    try:
        page = await _get_check_page(domain)
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
    except Exception as exc:
        # The window can close between us reading the cached context and
        # using it (e.g. the person just closed it by hand). Forget the
        # stale context/page and relaunch once instead of failing the check.
        if "closed" not in str(exc).lower():
            raise
        _check_contexts.pop(domain, None)
        _check_pages.pop(domain, None)
        page = await _get_check_page(domain)
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
    try:
        await _humanize(page)
    except Exception:  # noqa: BLE001 - best-effort; a check should still succeed without it
        pass
    return await page.content()


def _element_selector(tag: Optional[str], attributes: list[dict]) -> str:
    """Build a CSS selector for Playwright from the same tag/attribute-list
    a watch uses for detection, so 'the element we just found in stock' and
    'the element we click' are always the same one. Values are generated
    here (never typed by hand), so escaping them for a double-quoted CSS
    attribute value is enough to keep this safe."""
    parts = [tag or "*"]
    for attr in attributes:
        value = attr["value"].replace("\\", "\\\\").replace('"', '\\"')
        op = "*=" if attr.get("match_type") == "contains" else "="
        parts.append(f'[{attr["attribute"]}{op}"{value}"]')
    return "".join(parts)


async def click_matched_element(domain: str, tag: Optional[str], attributes: list[dict]) -> tuple[bool, str]:
    """Click the exact element a watch matched on (e.g. its 'Add to cart'
    button) in the same page that just found it in stock, so the click
    lands on a page that's already loaded and passed its stock check."""
    page = _check_pages.get(domain)
    if page is None or page.is_closed():
        return False, "No open check window for this site to click on"
    selector = _element_selector(tag, attributes)
    try:
        await page.locator(selector).first.click(timeout=5000)
        return True, "Clicked the matched element (e.g. added it to your cart)"
    except Exception as exc:  # noqa: BLE001 - surfaced to the UI, not fatal
        return False, f"Could not click the matched element automatically: {exc}"


async def close_check_context(domain: str) -> None:
    async with _lock:
        ctx = _check_contexts.pop(domain, None)
        _check_pages.pop(domain, None)
    if ctx is not None:
        await _safe_close(ctx)


async def open_login_window(domain: str, url: str) -> None:
    """Pop a real, visible browser window so the person can log in by hand."""
    await close_check_context(domain)
    async with _lock:
        if domain in _headed_contexts:
            return
        ctx = await _launch_visible_context(domain)
        _headed_contexts[domain] = ctx
        _watch_for_manual_close(domain, ctx)
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        await page.goto(url)


async def open_purchase_window(domain: str, url: str) -> None:
    """Bring up a visible, already-logged-in window on the product page so a
    human can finish checkout themselves. This never touches payment or
    places an order - only click_matched_element() (adding the item to the
    cart) happens automatically; entering shipping/payment info and
    submitting the order is always left to the person."""
    await close_check_context(domain)
    async with _lock:
        ctx = _headed_contexts.get(domain)
        if ctx is None:
            ctx = await _launch_visible_context(domain)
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
