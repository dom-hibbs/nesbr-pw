"""Extra best-effort shutdown hooks for cases uvicorn's own Ctrl+C handling
doesn't cover, so the app still disconnects cleanly from the browser (which
it leaves open) when someone stops it by closing the console/terminal
directly:

- Windows: closing the console window (or logging off/shutting down) sends a
  console control event, not a POSIX signal, so Python's normal SIGINT-based
  handling (what Ctrl+C uses, and what uvicorn already reacts to) never sees
  it at all.
- macOS/Linux: closing the terminal window typically sends SIGHUP to the
  foreground process, which Python's default disposition is to terminate on
  immediately - bypassing uvicorn's graceful SIGTERM-based shutdown (and
  this app's lifespan cleanup) entirely.
"""

import asyncio
import os
import signal
import sys
from typing import Awaitable, Callable

Cleanup = Callable[[], Awaitable[None]]

_console_handler_ref = None  # keeps the ctypes callback alive for the process


def install(loop: asyncio.AbstractEventLoop, cleanup: Cleanup) -> None:
    if sys.platform == "win32":
        _install_windows(loop, cleanup)
    else:
        _install_posix()


def _install_posix() -> None:
    def _on_sighup(signum, frame):
        # Re-raise as SIGTERM so uvicorn's own already-installed handler runs
        # its normal graceful shutdown (including this app's FastAPI
        # lifespan cleanup), instead of duplicating that logic here.
        os.kill(os.getpid(), signal.SIGTERM)

    try:
        signal.signal(signal.SIGHUP, _on_sighup)
    except (AttributeError, ValueError):
        pass  # no SIGHUP on this platform, or not called from the main thread


def _install_windows(loop: asyncio.AbstractEventLoop, cleanup: Cleanup) -> None:
    import ctypes
    from ctypes import wintypes

    global _console_handler_ref

    CTRL_CLOSE_EVENT = 2
    CTRL_LOGOFF_EVENT = 5
    CTRL_SHUTDOWN_EVENT = 6
    HANDLER_ROUTINE = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)

    def _handler(ctrl_type: int) -> bool:
        if ctrl_type not in (CTRL_CLOSE_EVENT, CTRL_LOGOFF_EVENT, CTRL_SHUTDOWN_EVENT):
            # Leave Ctrl+C/Ctrl+Break alone - Python's own SIGINT handling
            # (and uvicorn's graceful shutdown on top of it) already covers
            # those.
            return False
        try:
            asyncio.run_coroutine_threadsafe(cleanup(), loop).result(timeout=4)
        except Exception:  # noqa: BLE001 - best-effort; the process is exiting regardless
            pass
        return True

    _console_handler_ref = HANDLER_ROUTINE(_handler)
    ctypes.windll.kernel32.SetConsoleCtrlHandler(_console_handler_ref, True)
