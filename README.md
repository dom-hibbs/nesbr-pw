# Never Ending Stuff Buying Robot

A local app that watches a product page for you and alerts you the instant it's
back in stock, so you have a real shot at buying it before scalper bots or
slower shoppers do.

**What it does:** checks a product page on a schedule you choose, in a real,
visible browser window you can watch - one shared window for every site
you're watching, each with its own tab. When it looks in stock, it pops a
desktop alert (and a Discord message, if you set one up), automatically
clicks the same "Add to cart" element you told it to watch for, and brings
that site's tab - already logged in, if you've logged in to that site once
- to the front on the product page so you can finish up.

**What it deliberately does NOT do:** enter payment/shipping details or
complete checkout automatically. It adds the item to your cart and gets you
to the front of the line; submitting the actual order is always a real click
from a real person. That keeps it on the right side of most retailers' terms
of service, instead of being the same kind of full auto-checkout bot the
scalpers use.

## First-time setup (Windows)

1. Install [Python 3.12](https://www.python.org/downloads/release/python-3120/)
   if you don't already have it. During install, check the box that says
   **"Add python.exe to PATH"**. (Python 3.12 specifically - some of the
   packages this app uses don't yet ship ready-to-install builds for very new
   Python versions like 3.13/3.14, which causes confusing install failures.
   Having another Python version installed alongside it is fine.)
2. Double-click **`start.bat`** in this folder.
   - The first run installs everything it needs (a few minutes, one-time),
     and puts a **"Restock Watcher Browser"** shortcut on your desktop.
3. Open the app's browser by double-clicking **"Restock Watcher Browser"** on
   your desktop (or `open-browser.bat` in this folder). The app doesn't open
   it for you - until you do, the console window says it's waiting for it,
   and connects the moment it's open. A maximized Edge (or Chrome) window
   opens at `http://127.0.0.1:8000` - that's the app. Every site you watch
   opens as another tab in this same window.
   - It doesn't matter which you do first: open the browser, then run
     `start.bat`, or the other way round.
4. Leave the black console window open while you use the app - closing it
   stops the app (the browser stays open; closing it is up to you). To use
   it again later, double-click `start.bat` and the desktop shortcut again.

## First-time setup (macOS)

1. Install Python 3.12 if you don't already have it - either from
   [python.org](https://www.python.org/downloads/release/python-3120/) or
   with Homebrew: `brew install python@3.12`. (Python 3.12 specifically -
   some of the packages this app uses don't yet ship ready-to-install builds
   for very new Python versions like 3.13/3.14. Having another Python version
   installed alongside it is fine.)
2. Open Terminal in this folder (right-click the folder in Finder ->
   **"New Terminal at Folder"**), then run:
   ```
   ./start.sh
   ```
   - The first run installs everything it needs (a few minutes, one-time),
     and puts a **"Restock Watcher Browser"** shortcut on your desktop.
   - macOS will also ask you to allow notifications the first time one pops
     up - click **Allow** so you don't miss a restock alert.
3. Open the app's browser by double-clicking **"Restock Watcher Browser"** on
   your desktop (or running `./open-browser.sh` in this folder). The app
   doesn't open it for you - until you do, the Terminal says it's waiting for
   it, and connects the moment it's open. A Chrome (or Edge) window opens at
   `http://127.0.0.1:8000` - that's the app. Every site you watch opens as
   another tab in this same window.
4. Leave the Terminal window open while you use the app - closing it stops
   the app (the browser stays open). To use it again later, run `./start.sh`
   and open the browser again.

## Using it

1. **Find the element to watch**: on the product page, right-click the thing
   that changes between in-stock/out-of-stock (usually the "Add to cart"
   button, sometimes a "sold out" badge) and choose **Inspect**. Note its tag
   name (e.g. `button`) and a stable attribute/value on it (e.g.
   `data-testid="pdp-add-to-cart-12345"`, or `id="buy-now-button"`). Prefer
   `id` or `data-*` attributes over `class`, which frameworks often regenerate.
2. **Watch a product**: paste the product page URL, give it a name, say how
   many you want, and pick how often to check. Enter the HTML tag (optional)
   and one or more attribute/value pairs from step 1, and choose what counts
   as "in stock" - the element being **present** (e.g. the cart button
   exists), **absent** (e.g. a sold-out badge does *not* exist), or
   **enabled** (the button exists and isn't disabled). Each attribute can be
   matched **exactly**, or by **contains** if only part of the value is
   stable (e.g. a `data-testid` that has a product ID mixed into it, like
   `pdp-add-to-cart-12345` - matching "contains `add-to-cart`" survives that
   ID changing on a different product page). Click **"Test this page"**
   first to confirm it reads correctly before saving.
3. **(Optional) Log in to the vendor**: under "Vendor logins", click
   **Log in** next to a site - that site's tab in the app's browser window
   comes to the front so you can sign in by hand (this app never sees or
   stores your password, only the cookies the browser/the site normally keeps).
   Click **"I'm done"** when you're logged in. This makes the same tab that
   checks and later adds the item to your cart already signed in. It's
   optional - watching still works without it, though adding to cart
   obviously requires being logged in on sites that require an account to
   have a cart.
4. **(Optional) Discord alerts**: create a Discord webhook (Server Settings ->
   Integrations -> Webhooks -> New Webhook -> Copy URL) and paste it under
   Notifications, then click **Save**. Click **"Send test notification"** to
   confirm both desktop and Discord alerts work.
5. **When something is found**: you'll get a desktop popup, a sound, and (if
   configured) a Discord message; the matched element gets clicked
   automatically (e.g. added to your cart) in the same tab that just checked
   the page, and that tab comes to the front on the product page for you to
   finish checkout by hand. That watch pauses itself so it doesn't spam you -
   click **"Got it - resume watching"** to start checking it again (e.g. if
   you want to try for more).
6. **Editing a watch**: click **Edit** on any watch to change its name, URL,
   check interval, or what element it matches, without having to delete and
   re-add it.

## Notes on checking

Every check always renders the page in a real, visible browser window
(never headless), so you can watch it work and see anything odd (a
CAPTCHA, a block page) for yourself. That window is your own installed Edge
or Chrome (your default browser, if it's one of those), opened by you
through the "Restock Watcher Browser" shortcut - the app never launches or
closes it, it just connects to it once it's open. The shortcut starts the
browser with a remote-debugging port (9222), which is what lets the app find
and drive it; opening Edge/Chrome the normal way won't work. The app is one
tab, and each site you watch gets its own tab next to it, reused for every
check (and for logging in, or for the hand-off once something's found)
rather than opening a new tab or window each time. While the browser is
closed, checks simply pause until it's opened again. It uses its own
separate browser profile, not your everyday one (Edge/Chrome ignore the
remote-debugging port on your normal profile), so you'll log in to each
vendor once in this window rather than reusing the logins from your
everyday browser. Each check also adds small random
pauses and mouse movement so it doesn't behave like a perfectly regular
script. Aggressive anti-bot sites (Best Buy, for example) may still detect
and block it regardless - there's no getting around a site's bot detection
just by being visible.

There's no "guess from the page text" mode - you always tell it exactly
which HTML element to look for (by tag + attribute/value pairs), which is
more reliable than guessing and is how the "in stock" click target is known
precisely enough to click automatically.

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
  checkers.py         stock-detection logic (HTML tag/attribute matching)
  browser_manager.py  connects to the browser you opened (one tab per vendor)
  notifications.py    desktop + Discord alerts
  db.py               SQLite storage
  schemas.py           request validation
static/               the web UI (HTML/CSS/vanilla JS)
data/                 created on first run: the database and browser profiles
start.bat             one-click setup + launch on Windows
start.sh              one-click setup + launch on macOS/Linux
open-browser.bat      opens the app's browser on Windows (what the desktop
                       shortcut runs)
open-browser.sh       opens the app's browser on macOS/Linux
```
