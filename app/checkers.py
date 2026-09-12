"""Stock-detection logic: render the page with a real browser, then look for
the exact HTML element the user pointed at (an optional tag name plus one or
more attribute/value pairs, e.g. id="buy-now-button"), and decide in-stock
vs. out-of-stock from whether it's present, absent, or enabled. Each
attribute can require an exact value match or just that the value contains
a substring (e.g. a data-testid that has a product ID mixed into it)."""

import re
from dataclasses import dataclass
from typing import Optional

from bs4 import BeautifulSoup

from app import browser_manager


@dataclass
class CheckResult:
    in_stock: bool
    confident: bool
    message: str


def _attrs_filter(attributes: list[dict]) -> dict:
    attrs = {}
    for a in attributes:
        if a.get("match_type") == "contains":
            # re.escape treats the value as a literal substring, not a
            # user-supplied regex - this is just how BeautifulSoup does
            # "contains" matching (it special-cases compiled patterns).
            attrs[a["attribute"]] = re.compile(re.escape(a["value"]))
        else:
            attrs[a["attribute"]] = a["value"]
    return attrs


def _element_check(html: str, tag: Optional[str], attributes: list[dict], expect: str) -> CheckResult:
    soup = BeautifulSoup(html, "html.parser")
    attrs = _attrs_filter(attributes)
    try:
        matches = soup.find_all(name=tag, attrs=attrs)
    except Exception as exc:  # noqa: BLE001 - a bad attribute name is a config error, not a crash
        return CheckResult(False, False, f"Could not match that element: {exc}")

    if expect == "present":
        found = len(matches) > 0
        return CheckResult(found, True, f"Matched {len(matches)} element(s)" if found else "No matching element found")

    if expect == "absent":
        found = len(matches) == 0
        return CheckResult(found, True, "No matching element found (treated as in stock)" if found else f"Matched {len(matches)} element(s) (treated as out of stock)")

    if expect == "enabled":
        if not matches:
            return CheckResult(False, True, "No matching element found")
        el = matches[0]
        is_disabled = el.has_attr("disabled") or "disabled" in (el.get("class") or []) or el.get("aria-disabled") == "true"
        return CheckResult(not is_disabled, True, "Element is enabled" if not is_disabled else "Element is disabled")

    return CheckResult(False, False, f"Unknown expect mode: {expect}")


def evaluate_html(html: str, watch: dict) -> CheckResult:
    return _element_check(
        html,
        watch.get("match_tag"),
        watch.get("match_attributes") or [],
        watch.get("match_expect") or "present",
    )


async def check_stock(watch: dict) -> CheckResult:
    try:
        html = await browser_manager.fetch_rendered_html(watch["domain"], watch["url"])
    except Exception as exc:  # noqa: BLE001 - surfaced to the UI as the watch's status
        return CheckResult(False, False, f"Error checking page: {exc}")

    return evaluate_html(html, watch)
