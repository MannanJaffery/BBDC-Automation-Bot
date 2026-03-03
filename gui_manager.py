"""
BBDC Booking Bot – Multi-Account GUI Manager
─────────────────────────────────────────────
Launch and monitor multiple booking bots from a single tkinter dashboard.
Each bot runs in its own thread with an isolated browser instance.
"""

import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox
import threading
import queue
import re
from datetime import date, datetime
from dotenv import load_dotenv
from modules.bot_worker import BookingBot

load_dotenv()


# ─── Bot Instance Data ─────────────────────────────────────────────────────────

class BotInstance:
    """Tracks state for one running bot."""

    def __init__(self, bot_id, user_id, log_queue, stop_event):
        self.bot_id = bot_id
        self.user_id = user_id
        self.log_queue = log_queue
        self.stop_event = stop_event
        self.thread = None
        self.card_frame = None
        self.log_widget = None
        self.status_label = None


# ─── Main Application ──────────────────────────────────────────────────────────

class BotManagerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("BBDC Booking Bot Manager")
        self.root.geometry("960x720")
        self.root.minsize(720, 500)
        self.bots = {}
        self._bot_counter = 0
        self._build_ui()
        self._poll_logs()
        self.root.protocol("WM_DELETE_WINDOW", self._on_closing)

    # ── UI Construction ─────────────────────────────────────────────────────

    def _build_ui(self):
        # — Top bar —
        top = tk.Frame(self.root, pady=8)
        top.pack(fill=tk.X, padx=12)

        tk.Label(
            top, text="BBDC Bot Manager",
            font=("Segoe UI", 16, "bold"),
        ).pack(side=tk.LEFT)

        tk.Button(
            top, text="  + Launch New Bot  ",
            command=self._open_launch_modal,
            font=("Segoe UI", 10, "bold"),
            bg="#4CAF50", fg="white", relief=tk.FLAT, cursor="hand2",
        ).pack(side=tk.RIGHT)

        ttk.Separator(self.root, orient=tk.HORIZONTAL).pack(fill=tk.X, padx=12)

        # — Scrollable cards area —
        container = tk.Frame(self.root)
        container.pack(fill=tk.BOTH, expand=True, padx=12, pady=8)

        self._canvas = tk.Canvas(container, highlightthickness=0)
        scrollbar = ttk.Scrollbar(
            container, orient=tk.VERTICAL, command=self._canvas.yview,
        )
        self.cards_frame = tk.Frame(self._canvas)

        self.cards_frame.bind(
            "<Configure>",
            lambda e: self._canvas.configure(
                scrollregion=self._canvas.bbox("all"),
            ),
        )
        self._canvas_window = self._canvas.create_window(
            (0, 0), window=self.cards_frame, anchor=tk.NW,
        )
        self._canvas.configure(yscrollcommand=scrollbar.set)

        def _on_canvas_configure(event):
            self._canvas.itemconfig(self._canvas_window, width=event.width)

        self._canvas.bind("<Configure>", _on_canvas_configure)
        self._canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Mouse-wheel scrolling
        def _on_mousewheel(event):
            self._canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        self._canvas.bind_all("<MouseWheel>", _on_mousewheel)

        # — Placeholder label —
        self._placeholder = tk.Label(
            self.cards_frame,
            text='\n\n  No bots running.\n  Click "+ Launch New Bot" to get started.\n\n',
            font=("Segoe UI", 11), fg="gray",
        )
        self._placeholder.pack(pady=40)

    # ── Launch Modal ────────────────────────────────────────────────────────

    def _open_launch_modal(self):
        modal = tk.Toplevel(self.root)
        modal.title("New Bot Configuration")
        modal.geometry("440x520")
        modal.resizable(False, False)
        modal.transient(self.root)
        modal.grab_set()

        pad = {"padx": 20, "pady": 4}

        # — Credentials —
        tk.Label(
            modal, text="Credentials",
            font=("Segoe UI", 11, "bold"),
        ).pack(padx=20, anchor=tk.W, pady=(14, 4))

        tk.Label(modal, text="User ID:").pack(**pad, anchor=tk.W)
        id_entry = tk.Entry(modal, width=36, font=("Consolas", 10))
        id_entry.pack(**pad)

        tk.Label(modal, text="Password:").pack(**pad, anchor=tk.W)
        pass_entry = tk.Entry(modal, width=36, font=("Consolas", 10), show="\u2022")
        pass_entry.pack(**pad)

        ttk.Separator(modal, orient=tk.HORIZONTAL).pack(
            fill=tk.X, padx=20, pady=10,
        )

        # — Search Mode —
        tk.Label(
            modal, text="Search Mode",
            font=("Segoe UI", 11, "bold"),
        ).pack(**pad, anchor=tk.W)

        mode_var = tk.StringVar(value="specific")
        modes = [
            ("Specific Date", "specific"),
            ("Date Range", "range"),
            ("Whole Month", "month"),
        ]
        for label, val in modes:
            tk.Radiobutton(
                modal, text=label, variable=mode_var, value=val,
                font=("Segoe UI", 10),
            ).pack(padx=30, anchor=tk.W)

        ttk.Separator(modal, orient=tk.HORIZONTAL).pack(
            fill=tk.X, padx=20, pady=10,
        )

        # — Criteria —
        tk.Label(
            modal, text="Search Criteria",
            font=("Segoe UI", 11, "bold"),
        ).pack(**pad, anchor=tk.W)

        criteria_entry = tk.Entry(modal, width=36, font=("Consolas", 10))
        criteria_entry.pack(**pad)

        _HINTS = {
            "specific": "Format: DD/MM  (e.g. 15/03)",
            "range": "Format: DD/MM-DD/MM  (e.g. 01/03-15/03)",
            "month": "Format: MM/YYYY  (e.g. 03/2026)",
        }
        hint_lbl = tk.Label(
            modal, text=_HINTS["specific"],
            font=("Segoe UI", 8), fg="gray",
        )
        hint_lbl.pack(**pad, anchor=tk.W)

        def _update_hint(*_):
            hint_lbl.config(text=_HINTS.get(mode_var.get(), ""))

        mode_var.trace_add("write", _update_hint)

        # — Start button —
        def _on_start():
            uid = id_entry.get().strip()
            pwd = pass_entry.get().strip()
            mode = mode_var.get()
            raw = criteria_entry.get().strip()

            if not uid or not pwd or not raw:
                messagebox.showwarning(
                    "Missing Fields",
                    "All fields are required.",
                    parent=modal,
                )
                return

            date_config = _parse_criteria(mode, raw)
            if date_config is None:
                messagebox.showerror(
                    "Invalid Criteria",
                    "Check the format for the selected mode.",
                    parent=modal,
                )
                return

            modal.destroy()
            self._launch_bot(uid, pwd, date_config)

        tk.Button(
            modal, text="   Start Bot   ",
            command=_on_start,
            font=("Segoe UI", 10, "bold"),
            bg="#2196F3", fg="white", relief=tk.FLAT, cursor="hand2",
        ).pack(pady=18)

    # ── Bot Lifecycle ───────────────────────────────────────────────────────

    def _launch_bot(self, user_id, password, date_config):
        self._bot_counter += 1
        bot_id = f"bot-{self._bot_counter}"
        log_q = queue.Queue()
        stop_ev = threading.Event()

        bot = BotInstance(bot_id, user_id, log_q, stop_ev)
        self._create_bot_card(bot)

        booking_bot = BookingBot(
            user_id=user_id,
            password=password,
            date_config=date_config,
            logger_callback=log_q.put,
            stop_event=stop_ev,
        )

        thread = threading.Thread(
            target=booking_bot.run,
            daemon=True,
            name=f"BotThread-{user_id}-{bot_id}",
        )
        bot.thread = thread
        self.bots[bot_id] = bot

        # Remove placeholder if this is the first bot
        if self._placeholder:
            self._placeholder.destroy()
            self._placeholder = None

        thread.start()

    def _create_bot_card(self, bot):
        card = tk.LabelFrame(
            self.cards_frame,
            text=f"  {bot.user_id}  ({bot.bot_id})  ",
            font=("Segoe UI", 10, "bold"),
            padx=8, pady=6,
        )
        card.pack(fill=tk.X, padx=4, pady=6)

        # Status
        status = tk.Label(
            card, text="\u25cf Running", fg="#4CAF50",
            font=("Segoe UI", 9, "bold"),
        )
        status.pack(anchor=tk.W)

        # Log text area (dark theme)
        log_txt = scrolledtext.ScrolledText(
            card, height=10, wrap=tk.WORD,
            font=("Consolas", 9), state=tk.DISABLED,
            bg="#1e1e1e", fg="#d4d4d4",
            insertbackground="white",
        )
        log_txt.pack(fill=tk.BOTH, expand=True, pady=(4, 6))

        # Stop button
        tk.Button(
            card, text="  Stop Bot  ",
            command=lambda bid=bot.bot_id: self._stop_bot(bid),
            bg="#f44336", fg="white", relief=tk.FLAT,
            font=("Segoe UI", 9, "bold"), cursor="hand2",
        ).pack(anchor=tk.E)

        bot.card_frame = card
        bot.log_widget = log_txt
        bot.status_label = status

    def _stop_bot(self, bot_id):
        bot = self.bots.get(bot_id)
        if bot and not bot.stop_event.is_set():
            bot.stop_event.set()
            bot.log_queue.put("[System]: Stop signal sent. Shutting down...")
            if bot.status_label:
                bot.status_label.config(text="\u25cf Stopping...", fg="#FF9800")

    # ── Log Polling ─────────────────────────────────────────────────────────

    def _poll_logs(self):
        for bot in list(self.bots.values()):
            try:
                while True:
                    msg = bot.log_queue.get_nowait()
                    if bot.log_widget:
                        bot.log_widget.config(state=tk.NORMAL)
                        bot.log_widget.insert(tk.END, msg + "\n")
                        bot.log_widget.see(tk.END)
                        bot.log_widget.config(state=tk.DISABLED)
            except queue.Empty:
                pass

            # Update status when thread finishes
            if bot.thread and not bot.thread.is_alive():
                if bot.status_label:
                    current = bot.status_label.cget("text")
                    if current not in ("\u25cf Stopped", "\u25cf Finished"):
                        label = (
                            "\u25cf Stopped" if bot.stop_event.is_set()
                            else "\u25cf Finished"
                        )
                        bot.status_label.config(text=label, fg="#9E9E9E")

        self.root.after(100, self._poll_logs)

    # ── Window Close ────────────────────────────────────────────────────────

    def _on_closing(self):
        active = [
            b for b in self.bots.values()
            if b.thread and b.thread.is_alive()
        ]
        if active:
            if not messagebox.askokcancel(
                "Quit",
                f"{len(active)} bot(s) still running. Quit anyway?",
            ):
                return
            for bot in active:
                bot.stop_event.set()
        self.root.destroy()


# ─── Criteria Parsing ──────────────────────────────────────────────────────────

def _parse_criteria(mode, raw):
    """
    Parse the user's criteria string into a date_config dict
    compatible with the select_* functions in dateSelection.py.
    """
    current_year = datetime.now().year
    try:
        if mode == "specific":
            if not re.match(r"^\d{2}/\d{2}$", raw):
                return None
            day, month = raw.split("/")
            d = date(current_year, int(month), int(day))
            return {
                "type": "specific",
                "dates": [d],
                "month": None,
                "year": None,
            }

        elif mode == "range":
            if not re.match(r"^\d{2}/\d{2}-\d{2}/\d{2}$", raw):
                return None
            start_s, end_s = raw.split("-")
            sd, sm = start_s.split("/")
            ed, em = end_s.split("/")
            s = date(current_year, int(sm), int(sd))
            e = date(current_year, int(em), int(ed))
            if s > e:
                return None
            return {
                "type": "range",
                "dates": [s, e],
                "month": None,
                "year": None,
            }

        elif mode == "month":
            if not re.match(r"^\d{2}/\d{4}$", raw):
                return None
            m_str, y_str = raw.split("/")
            m = int(m_str)
            y = int(y_str)
            if m < 1 or m > 12:
                return None
            return {
                "type": "month",
                "dates": None,
                "month": m,
                "year": y,
            }
    except (ValueError, IndexError):
        return None
    return None


# ─── Entry Point ───────────────────────────────────────────────────────────────

def main():
    root = tk.Tk()
    BotManagerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
