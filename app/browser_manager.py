"""Owns all Playwright browser state.

The whole app lives in a single, visible browser window that the person
opens themselves - their own installed Edge or Chrome, started through the
"Restock Watcher Browser" desktop shortcut (or open-browser.bat /
open-browser.sh in the app folder). That shortcut starts the browser with a
remote-debugging port, which is what lets this app find the already-open
browser and drive it. The app never launches or closes the browser itself:
until it's open, it just waits (and says so in the console), and once it's
open it connects and keeps working in it - reconnecting automatically if the
person closes it and opens it again later.

Inside that window, the app's own UI is one tab, and every vendor domain
gets its own tab alongside it, created the first time it's needed and
reused after that for everything - routine stock checks (which just
navigate/refresh that tab), logging in by hand, and the hand-off once an
item is found in stock - instead of opening a new tab or window each time.

It can't be the person's everyday browser session, though: Chrome/Edge
ignore the remote-debugging port on the normal profile, so the shortcut
uses its own dedicated profile (logins made in it persist across restarts).
"""

import asyncio
import os
import random
import sys
from typing import Optional
from urllib.parse import urlparse

import httpx
from playwright.async_api import Browser, BrowserContext, Page, Playwright, async_playwright
from playwright_stealth import Stealth

from app import db

APP_URL = os.environ.get("APP_URL", "http://127.0.0.1:8000")
# Must match the port open-browser.bat / open-browser.sh start the browser with.
DEBUG_PORT = 9222
CDP_URL = f"http://127.0.0.1:{DEBUG_PORT}"
POLL_SECONDS = 2

if sys.platform == "win32":
    OPEN_HINT = (
        'double-click "Restock Watcher Browser" on your desktop '
        "(or open-browser.bat in the app folder)"
    )
elif sys.platform == "darwin":
    OPEN_HINT = (
        'double-click "Restock Watcher Browser" on your desktop '
        "(or run ./open-browser.sh in the app folder)"
    )
else:
    OPEN_HINT = "run ./open-browser.sh in the app folder"


class BrowserNotOpen(RuntimeError):
    pass


_stealth = Stealth()
_playwright: Optional[Playwright] = None
_browser: Optional[Browser] = None
_context: Optional[BrowserContext] = None
_app_page: Optional[Page] = None
_pages: dict[str, Page] = {}
_login_pending: set[str] = set()
_lock = asyncio.Lock()
_connect_task: Optional[asyncio.Task] = None  # held so it isn't garbage-collected mid-run


def _domain_of(url: str) -> str:
    """Same normalization main.py uses for a watch's domain."""
    netloc = urlparse(url).netloc.lower()
    return netloc[4:] if netloc.startswith("www.") else netloc


def is_connected() -> bool:
    return _context is not None


async def startup() -> None:
    global _playwright, _connect_task
    _playwright = await async_playwright().start()
    _connect_task = asyncio.create_task(_connect_loop())


async def _debug_port_open() -> bool:
    try:
        async with httpx.AsyncClient(timeout=1) as client:
            resp = await client.get(f"{CDP_URL}/json/version")
            return resp.status_code == 200
    except httpx.HTTPError:
        return False


def _print_waiting() -> None:
    print(
        "\n"
        "============================================================\n"
        " Waiting for the browser to be opened...\n"
        f" To open it, {OPEN_HINT}.\n"
        " The app connects to it automatically as soon as it's open.\n"
        "============================================================\n",
        flush=True,
    )


async def _connect_loop() -> None:
    """Runs for the app's whole lifetime: waits for the browser to be
    opened, connects to it, and after it's closed waits for it again."""
    told = False
    while True:
        if _context is None:
            if await _debug_port_open():
                try:
                    await _connect()
                    print("[browser] connected to the open browser", flush=True)
                except Exception as exc:  # noqa: BLE001 - try again next poll
                    print(f"[browser] couldn't connect to the open browser: {exc}")
                told = False
            elif not told:
                _print_waiting()
                told = True
        await asyncio.sleep(POLL_SECONDS)


def _is_blank(url: str) -> bool:
    return url in ("", "about:blank") or url.startswith(
        ("chrome-error://", "chrome://newtab", "edge://newtab", "chrome-search://")
    )


async def _connect() -> None:
    global _browser, _context, _app_page
    async with _lock:
        if _context is not None:
            return
        browser = await _playwright.chromium.connect_over_cdp(CDP_URL)
        # Connecting over CDP exposes the browser's own (persistent-profile)
        # context as its first context - that's the window the person opened.
        ctx = browser.contexts[0] if browser.contexts else await browser.new_context(no_viewport=True)
        # Applies to every page in the context opened or navigated from now
        # on, so every vendor tab inherits it automatically.
        await _stealth.apply_stealth_async(ctx)
        browser.on("disconnected", _on_disconnected)

        # Re-adopt tabs left over from an earlier run (the app never closes
        # the browser, so they survive an app restart) instead of opening
        # duplicates: the app UI's tab, and one tab per watched domain.
        known = set(db.known_domains())
        app_page = None
        blank_page = None
        for page in ctx.pages:
            if page.url.startswith(APP_URL):
                app_page = app_page or page
            elif _is_blank(page.url):
                blank_page = blank_page or page
            else:
                domain = _domain_of(page.url)
                if domain in known and domain not in _pages:
                    _track_page(domain, page)
        # A tab still showing a blank/"can't reach this page" screen (e.g.
        # the browser was opened before the app was running) becomes the
        # app UI's tab.
        app_page = app_page or blank_page or await ctx.new_page()

        _browser = browser
        _context = ctx
        _app_page = app_page
    await _load_app_ui(app_page)


async def _load_app_ui(page: Page) -> None:
    """(Re)load the app UI in its tab - this is also what fixes a tab that
    tried to load it before the web server was up."""
    for _ in range(20):
        try:
            await page.goto(APP_URL)
            await page.bring_to_front()
            return
        except Exception:  # noqa: BLE001 - server not up yet
            await asyncio.sleep(0.5)


async def shutdown() -> None:
    """Disconnect from the browser but leave it open - the person opened
    it, so it's theirs to close (and its tabs get re-adopted next run)."""
    global _playwright, _connect_task
    if _connect_task is not None:
        _connect_task.cancel()
        _connect_task = None
    _on_disconnected()
    if _playwright:
        # Stopping the Playwright driver only drops the CDP connection; it
        # doesn't close a browser it didn't launch.
        await _playwright.stop()
        _playwright = None


def _on_disconnected(_=None) -> None:
    """The browser was closed (or the connection dropped): forget every tab
    so the connect loop waits for it to be opened again and then starts
    fresh, instead of trying to reuse pages that no longer exist."""
    global _browser, _context, _app_page
    _browser = None
    _context = None
    _app_page = None
    _pages.clear()
    _login_pending.clear()


def _forget_page(domain: str, _=None) -> None:
    """If the person closes just one tab by hand, forget it so the next
    check/login/purchase for that domain opens a fresh tab instead of
    trying to reuse one that's already gone."""
    _pages.pop(domain, None)


def _track_page(domain: str, page: Page) -> None:
    page.on("close", lambda _=None, d=domain: _forget_page(d))
    _pages[domain] = page


async def _get_context() -> BrowserContext:
    if _context is None:
        raise BrowserNotOpen(f"The browser isn't open - to open it, {OPEN_HINT}")
    return _context


async def _get_page(domain: str) -> Page:
    """This domain's tab in the shared window - reusing the existing one if
    it's still open, opening a fresh tab for it otherwise."""
    ctx = await _get_context()
    page = _pages.get(domain)
    if page is not None and not page.is_closed():
        return page
    page = await ctx.new_page()
    _track_page(domain, page)
    return page


def status(domain: str) -> dict:
    page = _pages.get(domain)
    return {
        "check_window_active": page is not None and not page.is_closed(),
        "headed_active": domain in _login_pending,
    }


async def _humanize(page: Page) -> None:
    """Small random pauses and mouse movement after a check's page load, so
    routine checks don't look like a script hitting the page at
    machine-precise timing with no on-page activity."""
    await page.wait_for_timeout(random.randint(400, 1400))
    vp = await page.evaluate("({width: window.innerWidth, height: window.innerHeight})")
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
        page = await _get_page(domain)
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
    except BrowserNotOpen:
        raise
    except Exception as exc:
        # The tab can close between us reading the cached reference and
        # using it (e.g. the person just closed it by hand). Forget the
        # stale page and retry once instead of failing the check.
        if "closed" not in str(exc).lower():
            raise
        _pages.pop(domain, None)
        page = await _get_page(domain)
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
    button) in the same tab that just found it in stock, so the click lands
    on a page that's already loaded and passed its stock check."""
    page = _pages.get(domain)
    if page is None or page.is_closed():
        return False, "No open tab for this site to click on"
    selector = _element_selector(tag, attributes)
    try:
        await page.locator(selector).first.click(timeout=5000)
        return True, "Clicked the matched element (e.g. added it to your cart)"
    except Exception as exc:  # noqa: BLE001 - surfaced to the UI, not fatal
        return False, f"Could not click the matched element automatically: {exc}"


async def open_login_window(domain: str, url: str) -> None:
    """Bring this vendor's tab to the front, navigated to its homepage, so
    the person can log in by hand."""
    page = await _get_page(domain)
    await page.goto(url)
    await page.bring_to_front()
    _login_pending.add(domain)


async def login_done(domain: str) -> None:
    """The person is done logging in - the tab just stays open (and gets
    reused for this domain's next check) rather than being closed."""
    _login_pending.discard(domain)


async def close_tab(domain: str) -> None:
    """Explicitly close (rather than just stop watching) this domain's tab,
    e.g. to cancel a login in progress."""
    _login_pending.discard(domain)
    page = _pages.pop(domain, None)
    if page is not None:
        try:
            await page.close()
        except Exception:  # noqa: BLE001 - already closed
            pass


async def open_purchase_window(domain: str, url: str) -> None:
    """Bring this vendor's tab to the front on the product page so a human
    can finish checkout themselves - reusing the very tab that just found
    the item in stock (and had its matched element clicked), rather than
    opening a fresh one. This never touches payment or places an order -
    only click_matched_element() (adding the item to the cart) happens
    automatically; entering shipping/payment info and submitting the order
    is always left to the person."""
    page = await _get_page(domain)
    if page.url != url:
        await page.goto(url)
    await page.bring_to_front()
