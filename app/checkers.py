"""Stock-detection logic. Two independent concerns live here:

1. How to fetch the page (plain HTTP request vs. a real rendered browser).
2. How to decide "in stock or not" from what came back (an automatic
   heuristic that scans page text, or a user-supplied CSS selector rule).
"""

from dataclasses import dataclass
from typing import Optional

import httpx
from bs4 import BeautifulSoup

from app import browser_manager

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
)

OUT_OF_STOCK_PHRASES = [
    "out of stock",
    "out-of-stock",
    "sold out",
    "currently unavailable",
    "temporarily out of stock",
    "notify me when available",
    "email me when available",
    "email when available",
    "sign up for restock",
    "restock notification",
    "unavailable online",
    "not available",
    "coming soon",
    "waitlist",
]

IN_STOCK_PHRASES = [
    "add to cart",
    "add to bag",
    "add to basket",
    "buy now",
    "ship it",
    "in stock",
    "available now",
]


@dataclass
class CheckResult:
    in_stock: bool
    confident: bool
    message: str


def _visible_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    return soup.get_text(separator=" ").lower()


def _auto_heuristic(html: str) -> CheckResult:
    text = _visible_text(html)
    for phrase in OUT_OF_STOCK_PHRASES:
        if phrase in text:
            return CheckResult(False, True, f"Found phrase: \"{phrase}\"")
    for phrase in IN_STOCK_PHRASES:
        if phrase in text:
            return CheckResult(True, True, f"Found phrase: \"{phrase}\"")
    return CheckResult(False, False, "Could not find a clear in-stock/out-of-stock signal")


def _selector_check(html: str, selector: str, expect: str) -> CheckResult:
    soup = BeautifulSoup(html, "html.parser")
    matches = soup.select(selector)

    if expect == "present":
        found = len(matches) > 0
        return CheckResult(found, True, f"Selector matched {len(matches)} element(s)" if found else "Selector did not match")

    if expect == "absent":
        found = len(matches) == 0
        return CheckResult(found, True, "Selector did not match (treated as in stock)" if found else f"Selector matched {len(matches)} element(s) (treated as out of stock)")

    if expect == "enabled":
        if not matches:
            return CheckResult(False, True, "Selector did not match any element")
        el = matches[0]
        is_disabled = el.has_attr("disabled") or "disabled" in (el.get("class") or []) or el.get("aria-disabled") == "true"
        return CheckResult(not is_disabled, True, "Element is enabled" if not is_disabled else "Element is disabled")

    return CheckResult(False, False, f"Unknown expect mode: {expect}")


def evaluate_html(html: str, watch: dict) -> CheckResult:
    if watch.get("detection_mode") == "selector" and watch.get("selector"):
        return _selector_check(html, watch["selector"], watch.get("selector_expect") or "present")
    return _auto_heuristic(html)


async def fetch_http(url: str) -> str:
    headers = {"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"}
    async with httpx.AsyncClient(headers=headers, follow_redirects=True, timeout=20) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        return resp.text


async def check_stock(watch: dict) -> CheckResult:
    try:
        if watch.get("monitor_mode") == "browser":
            html = await browser_manager.fetch_rendered_html(watch["domain"], watch["url"])
        else:
            html = await fetch_http(watch["url"])
    except Exception as exc:  # noqa: BLE001 - surfaced to the UI as the watch's status
        return CheckResult(False, False, f"Error checking page: {exc}")

    return evaluate_html(html, watch)
