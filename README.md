# Restock Watcher

A local app that watches a product page for you and alerts you the instant it's
back in stock, so you have a real shot at buying it before scalper bots or
slower shoppers do.

**What it does:** checks a product page on a schedule you choose, and when it
looks in stock, pops a desktop alert (and a Discord message, if you set one
up) and opens a browser window - already logged in, if you've logged in to
that site once - right on the product page so you can click "Add to cart" /
"Buy" yourself.

**What it deliberately does NOT do:** click Buy for you, enter payment
details, or complete checkout automatically. It gets you to the front of the
line and puts the page in front of you; the purchase is always a real click
from a real person. That keeps it on the right side of most retailers' terms
of service, instead of being the same kind of bot the scalpers use.

## First-time setup (Windows)

1. Install [Python 3.11+](https://www.python.org/downloads/) if you don't
   already have it. During install, check the box that says **"Add python.exe
   to PATH"**.
2. Double-click **`start.bat`** in this folder.
   - The first run installs everything it needs (a few minutes, one-time).
   - After that, a browser window opens automatically at
     `http://127.0.0.1:8000` - that's the app.
3. Leave the black console window open while you use the app - closing it
   stops the app. To use it again later, just double-click `start.bat` again.

## Using it

1. **Watch a product**: paste the product page URL, give it a name, say how
   many you want, and pick how often to check. Click **"Test this page"**
   first to make sure it correctly reads the page as in-stock/out-of-stock
   before saving.
2. **(Optional) Log in to the vendor**: under "Vendor logins", click
   **Log in** next to a site - a real browser window opens so you can sign in
   by hand (this app never sees or stores your password, only the cookies
   Chrome/the site normally keeps). Click **"I'm done"** when you're logged
   in. This makes the automatic browser window that pops up on a restock
   already signed in and ready to check out fast. It's optional - watching
   still works without it.
3. **(Optional) Discord alerts**: create a Discord webhook (Server Settings ->
   Integrations -> Webhooks -> New Webhook -> Copy URL) and paste it under
   Notifications, then click **Save**. Click **"Send test notification"** to
   confirm both desktop and Discord alerts work.
4. **When something is found**: you'll get a desktop popup, a sound, and (if
   configured) a Discord message, and a browser window will jump to the
   product page for you. That watch pauses itself so it doesn't spam you -
   click **"Got it - resume watching"** to start checking it again (e.g. if
   you want to try for more).

## Notes on the checking methods

- **Quick check (recommended)**: fetches the page directly, no browser
  window, very light on resources. Works for most sites.
- **Full browser check**: renders the page like a real browser (handles sites
  that load stock info via JavaScript) and can use your logged-in session for
  that site. Slower and heavier - use it only if the quick check can't
  correctly tell in-stock from out-of-stock in your test.
- **Advanced / CSS selector mode**: if the automatic "look for common
  in-stock/out-of-stock wording" heuristic gets it wrong on a particular
  site, turn on "Advanced" and give it a CSS selector (found via your
  browser's "Inspect Element") to check instead - e.g. "the `#buy-box`
  element must exist" or "the add-to-cart button must not have `disabled`".

## A word on responsible use

This tool is meant to level the playing field for individual buyers, not to
run at scale or resell anything. Please:

- Only watch items you personally intend to buy, in reasonable quantities.
- Respect the vendor's terms of service and purchase limits.
- Don't run many instances against the same site from the same machine/IP in
  a way that looks like an attack - keep check intervals reasonable (seconds,
  not sub-second hammering).

## Project layout

```
app/                 FastAPI backend
  main.py            HTTP + WebSocket routes
  monitor.py         background scheduler that checks each watch
  checkers.py         stock-detection logic (heuristic + CSS selector)
  browser_manager.py  Playwright persistent browser sessions per vendor
  notifications.py    desktop + Discord alerts
  db.py               SQLite storage
  schemas.py           request validation
static/               the web UI (HTML/CSS/vanilla JS)
data/                 created on first run: the database and browser profiles
start.bat             one-click setup + launch on Windows
```
