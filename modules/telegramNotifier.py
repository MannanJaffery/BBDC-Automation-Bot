"""
Telegram Bot Notification Module
─────────────────────────────────
Sends a one-shot alert via the Telegram Bot API when a booking slot is
secured and the browser is awaiting manual CAPTCHA entry.

Usage:
    from modules.telegramNotifier import send_captcha_alert

    send_captcha_alert(slot_details="08:30 AM – 10:30 AM, 15 Mar 2026")

Design guarantees:
    • Idempotent  – only the first call per process sends a message;
                    subsequent calls are silently ignored.
    • Non-blocking to caller logic – network errors are caught internally
                    and logged to stdout; they never propagate.
"""

import os
from dotenv import load_dotenv

load_dotenv()

_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
_CHAT_ID = os.getenv("TELEGRAM_BOT_CHAT_ID")

# Idempotency flag: ensures exactly one notification per booking attempt
_notification_sent = False


def send_captcha_alert(slot_details: str = "") -> bool:
    """
    Send a formatted Telegram message indicating a slot has been locked
    and the CAPTCHA is waiting for manual input.

    Args:
        slot_details: Optional human-readable string describing the booked
                      slot (date, time, etc.).  Included in the message body
                      when provided.

    Returns:
        True  if the message was sent successfully (or was already sent).
        False if the send failed (details are printed to stdout).
    """
    global _notification_sent

    # ── Idempotency guard ───────────────────────────────────────────────────
    if _notification_sent:
        return True

    # ── Validate credentials ────────────────────────────────────────────────
    if not _BOT_TOKEN or not _CHAT_ID:
        print(
            "[Telegram]: BOT_TOKEN or CHAT_ID missing in .env – "
            "notification skipped."
        )
        return False

    # ── Build message ───────────────────────────────────────────────────────
    lines = [
        "*BBDC Slot Secured!*",
        "",
    ]

    if slot_details:
        # slot_details expected format: "15 March 2026 | 08:30 AM – 10:30 AM"
        parts = slot_details.split("|", 1)
        date_part = parts[0].strip()
        session_part = parts[1].strip() if len(parts) > 1 else None
        lines.append(f"Date: *{date_part}*")
        if session_part:
            lines.append(f"Session: *{session_part}*")
    else:
        lines.append("A booking slot has been locked.")

    lines.append("")
    lines.append("_Solve the CAPTCHA in the browser to finalize._")

    message_text = "\n".join(lines)

    # ── Send via Telegram Bot API ───────────────────────────────────────────
    url = f"https://api.telegram.org/bot{_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": _CHAT_ID,
        "text": message_text,
        "parse_mode": "Markdown",
    }

    try:
        import requests  # local import to keep module lightweight

        response = requests.post(url, json=payload, timeout=10)
        if response.ok:
            _notification_sent = True
            print("[Telegram]: CAPTCHA alert sent successfully.")
            return True
        else:
            print(
                f"[Telegram]: API returned {response.status_code} – "
                f"{response.text}"
            )
            return False

    except Exception as exc:
        print(f"[Telegram]: Failed to send alert – {exc}")
        return False


def reset_notification_flag() -> None:
    """
    Reset the idempotency flag so a new notification can be sent.
    Call this at the start of a fresh booking attempt if the same process
    is reused for multiple runs.
    """
    global _notification_sent
    _notification_sent = False
