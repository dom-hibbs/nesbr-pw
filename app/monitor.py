"""Background loop that keeps every active watch checked on its own
schedule, without blocking the web server. A single tick loop scans the
watch list and hands each due watch off to its own asyncio task, so a slow
check on one product never delays the others."""

import asyncio
import random
import time

from app import browser_manager, checkers, db, notifications, ws

TICK_SECONDS = 2

_next_check_at: dict[int, float] = {}
_in_flight: set[int] = set()
_stop_event: asyncio.Event | None = None


async def run_forever() -> None:
    global _stop_event
    _stop_event = asyncio.Event()
    while not _stop_event.is_set():
        try:
            await _tick()
        except Exception as exc:  # noqa: BLE001 - the loop must never die
            print(f"[monitor] tick error: {exc}")
        try:
            await asyncio.wait_for(_stop_event.wait(), timeout=TICK_SECONDS)
        except asyncio.TimeoutError:
            pass


def stop() -> None:
    if _stop_event is not None:
        _stop_event.set()


def reset_schedule(watch_id: int) -> None:
    """Force a watch to be (re)checked on the very next tick."""
    _next_check_at[watch_id] = 0


async def _tick() -> None:
    # Every check runs in the person's open browser - until it's open (or
    # after it's closed), hold off instead of failing every watch.
    if not browser_manager.is_connected():
        return
    now = time.time()
    for watch in db.list_watches():
        if watch["status"] != "active":
            continue
        wid = watch["id"]
        if wid in _in_flight:
            continue
        due_at = _next_check_at.get(wid, 0)
        if now >= due_at:
            interval = max(watch["check_interval_seconds"], 5)
            # A little random jitter so checks don't land at machine-precise
            # intervals, which is itself a signal bot-detection looks for.
            _next_check_at[wid] = now + interval + random.uniform(0, min(5, interval * 0.2))
            asyncio.create_task(_check_one(watch))


async def _check_one(watch: dict) -> None:
    wid = watch["id"]
    _in_flight.add(wid)
    try:
        result = await checkers.check_stock(watch)
        # A check takes a few seconds - re-read the watch so one that was
        # turned off (or deleted) meanwhile stays that way, instead of this
        # result switching it back on or firing its in-stock actions.
        current = db.get_watch(wid)
        if current is None:
            return
        found = result.in_stock and result.confident and current["status"] != "paused"
        new_status = "paused" if current["status"] == "paused" else ("found" if found else "active")
        db.record_check_result(wid, new_status, result.message)
        await ws.manager.broadcast({"type": "watch_update", "watch": db.get_watch(wid)})

        if found:
            errors = []
            # Only auto-click when the matched element is the actionable one
            # (e.g. an "Add to cart" button) - in "absent" mode the watch is
            # matching something like a "sold out" badge, not a button.
            if watch.get("match_expect") in ("present", "enabled"):
                clicked, click_message = await browser_manager.click_matched_element(
                    watch["domain"], watch.get("match_tag"), watch.get("match_attributes") or []
                )
                if not clicked:
                    errors.append(click_message)
            errors += await notifications.notify_stock_found(watch)
            try:
                await browser_manager.open_purchase_window(watch["domain"], watch["url"])
            except Exception as exc:  # noqa: BLE001
                errors.append(f"Could not open a browser window automatically: {exc}")
            if errors:
                await ws.manager.broadcast(
                    {"type": "notification_errors", "watch_id": wid, "errors": errors}
                )
    finally:
        _in_flight.discard(wid)


async def check_now(watch: dict) -> checkers.CheckResult:
    """Run a single check immediately, outside the schedule - used by the
    'Test' button so a user can validate a new watch before saving it."""
    return await checkers.check_stock(watch)
