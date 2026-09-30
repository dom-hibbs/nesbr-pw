import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import browser_manager, db, monitor, notifications, schemas, shutdown_hooks, ws

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

_monitor_task: asyncio.Task | None = None


def _domain_of(url: str) -> str:
    netloc = urlparse(url).netloc.lower()
    return netloc[4:] if netloc.startswith("www.") else netloc


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _monitor_task
    db.init_db()
    await browser_manager.startup()
    shutdown_hooks.install(asyncio.get_running_loop(), browser_manager.shutdown)
    _monitor_task = asyncio.create_task(monitor.run_forever())
    yield
    monitor.stop()
    if _monitor_task:
        await asyncio.wait([_monitor_task], timeout=5)
    await browser_manager.shutdown()


app = FastAPI(title="Never Ending Stuff Buying Robot", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
async def index():
    return FileResponse(str(STATIC_DIR / "index.html"))


# ---- watches ----

@app.get("/api/watches")
async def api_list_watches():
    return db.list_watches()


@app.post("/api/watches")
async def api_create_watch(payload: schemas.WatchCreate):
    data = payload.model_dump()
    data["domain"] = _domain_of(data["url"])
    watch = db.create_watch(data)
    monitor.reset_schedule(watch["id"])
    return watch


@app.put("/api/watches/{watch_id}")
async def api_update_watch(watch_id: int, payload: schemas.WatchUpdate):
    existing = db.get_watch(watch_id)
    if not existing:
        raise HTTPException(404, "Watch not found")
    fields = {k: v for k, v in payload.model_dump().items() if v is not None}
    if "url" in fields:
        fields["domain"] = _domain_of(fields["url"])
    updated = db.update_watch(watch_id, fields)
    if fields.get("status") == "active" or "check_interval_seconds" in fields:
        monitor.reset_schedule(watch_id)
    return updated


@app.delete("/api/watches/{watch_id}")
async def api_delete_watch(watch_id: int):
    if not db.get_watch(watch_id):
        raise HTTPException(404, "Watch not found")
    db.delete_watch(watch_id)
    return {"ok": True}


@app.post("/api/watches/{watch_id}/reset")
async def api_reset_watch(watch_id: int):
    watch = db.get_watch(watch_id)
    if not watch:
        raise HTTPException(404, "Watch not found")
    updated = db.update_watch(watch_id, {"status": "active", "last_result": "Reset - waiting for next check"})
    monitor.reset_schedule(watch_id)
    return updated


@app.post("/api/watches/{watch_id}/check-now")
async def api_check_now(watch_id: int):
    watch = db.get_watch(watch_id)
    if not watch:
        raise HTTPException(404, "Watch not found")
    result = await monitor.check_now(watch)
    return {"in_stock": result.in_stock, "confident": result.confident, "message": result.message}


@app.post("/api/test-check")
async def api_test_check(payload: schemas.TestCheckRequest):
    fake_watch = {
        "url": payload.url,
        "domain": _domain_of(payload.url),
        "match_tag": payload.match_tag,
        "match_attributes": [a.model_dump() for a in payload.match_attributes],
        "match_expect": payload.match_expect,
    }
    result = await monitor.check_now(fake_watch)
    return {"in_stock": result.in_stock, "confident": result.confident, "message": result.message}


# ---- vendor logins ----

@app.get("/api/vendors")
async def api_list_vendors():
    domains = sorted(set(db.known_domains()))
    out = []
    for domain in domains:
        login = db.get_vendor_login(domain)
        out.append({**login, **browser_manager.status(domain)})
    return out


@app.post("/api/vendors/{domain}/login")
async def api_vendor_login(domain: str):
    url = f"https://{domain}/"
    try:
        await browser_manager.open_login_window(domain, url)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True}


@app.post("/api/vendors/{domain}/login/done")
async def api_vendor_login_done(domain: str):
    await browser_manager.login_done(domain)
    db.set_vendor_login(domain, True)
    return {"ok": True}


@app.post("/api/vendors/{domain}/close-window")
async def api_vendor_close_window(domain: str):
    await browser_manager.close_tab(domain)
    return {"ok": True}


# ---- settings ----

@app.get("/api/settings")
async def api_get_settings():
    settings = db.all_settings()
    return {"discord_webhook_url": settings.get("discord_webhook_url", "")}


@app.post("/api/settings")
async def api_save_settings(payload: schemas.SettingsUpdate):
    if payload.discord_webhook_url is not None:
        db.set_setting("discord_webhook_url", payload.discord_webhook_url)
    return {"ok": True}


@app.post("/api/settings/test-notification")
async def api_test_notification():
    errors = await notifications.send_test_notification()
    return {"errors": errors}


# ---- websocket ----

@app.websocket("/ws")
async def ws_endpoint(websocket: WebSocket):
    await ws.manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await ws.manager.disconnect(websocket)
