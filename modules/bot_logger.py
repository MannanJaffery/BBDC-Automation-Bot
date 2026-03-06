"""
Thread-safe logging and stop-signal registry for multi-bot execution.
─────────────────────────────────────────────────────────────────────
Each bot thread registers its own logger_callback, stop Event, and
user_id via register_thread().  All modules use bot_print() instead
of print() so log output is routed to the correct GUI text widget.

When no thread is registered (e.g. standalone main.py execution),
bot_print() falls back to the built-in print().
"""

import threading


class BotStoppedException(Exception):
    """Raised when a bot thread detects the user-requested stop signal."""
    pass


class SessionKickedException(Exception):
    """Raised when the server drops the session and redirects to login."""
    pass


_lock = threading.Lock()
_registry = {}  # thread-ident -> {"callback": callable, "stop": Event, "user_id": str}


def register_thread(logger_callback=None, stop_event=None, user_id=None):
    """
    Register the calling thread's logging callback, optional stop event,
    and user ID.

    Args:
        logger_callback: Any callable(str) – e.g. queue.put, print, or a
                         custom function.  When None, bot_print falls back
                         to the built-in print().
        stop_event:      threading.Event checked by is_stopped().
        user_id:         The account ID this thread is operating on.
    """
    tid = threading.current_thread().ident
    with _lock:
        _registry[tid] = {
            "callback": logger_callback,
            "stop": stop_event,
            "user_id": user_id,
        }


def unregister_thread():
    """Remove the calling thread from the registry."""
    tid = threading.current_thread().ident
    with _lock:
        _registry.pop(tid, None)


def bot_print(*args, **kwargs):
    """
    Drop-in replacement for print().
    Routes output to the registered logger_callback for the current thread,
    or falls back to the built-in print() if no callback is registered.
    """
    msg = " ".join(str(a) for a in args)
    tid = threading.current_thread().ident
    with _lock:
        data = _registry.get(tid)
    if data and data.get("callback"):
        try:
            data["callback"](msg)
        except Exception:
            print(msg)
    else:
        print(msg)


def is_stopped():
    """Return True if the current thread's stop event has been set."""
    tid = threading.current_thread().ident
    with _lock:
        data = _registry.get(tid)
    if data and data.get("stop"):
        return data["stop"].is_set()
    return False


def get_user_id():
    """Return the user_id registered for the calling thread, or None."""
    tid = threading.current_thread().ident
    with _lock:
        data = _registry.get(tid)
    if data:
        return data.get("user_id")
    return None
