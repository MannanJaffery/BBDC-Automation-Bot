"""
Bot Worker – BookingBot class for isolated, threaded execution.
───────────────────────────────────────────────────────────────
Each BookingBot instance encapsulates credentials, search config,
a logger_callback, and a stop signal.  Designed to run in its own
thread with its own asyncio event loop and Playwright browser.

Usage (GUI):
    bot = BookingBot(
        user_id="108l16101989",
        password="162099",
        date_config={"type": "specific", "dates": [date(2026,3,15)], ...},
        logger_callback=log_queue.put,
        stop_event=threading.Event(),
    )
    threading.Thread(target=bot.run, daemon=True).start()

Usage (Standalone):
    bot = BookingBot(
        user_id="108l16101989",
        password="162099",
        date_config=config,
        logger_callback=print,
    )
    bot.run()
"""

import asyncio
import threading
from dotenv import load_dotenv
from modules.bot_logger import (
    register_thread,
    unregister_thread,
    bot_print,
    is_stopped,
    BotStoppedException,
)


class BookingBot:
    """
    Encapsulates one complete booking automation run.

    Args:
        user_id:         BBDC login ID.
        password:        BBDC login password.
        date_config:     Dict with keys 'type', 'dates', 'month', 'year'
                         (same format as get_date_selection() returns).
        logger_callback: Any callable(str) – receives every log line.
                         Typically queue.put (GUI) or print (CLI).
        stop_event:      Optional threading.Event.  Set it to signal
                         the bot to shut down gracefully.
    """

    def __init__(
        self,
        user_id: str,
        password: str,
        date_config: dict,
        logger_callback=None,
        stop_event: threading.Event = None,
    ):
        self.user_id = user_id
        self.password = password
        self.date_config = date_config
        self.logger_callback = logger_callback or print
        self.stop_event = stop_event or threading.Event()

    # ── Thread entry point ──────────────────────────────────────────────

    def run(self):
        """
        Synchronous entry point – safe to pass directly as a
        threading.Thread target.  Registers the thread for logging,
        runs the async booking flow, then cleans up.
        """
        load_dotenv()
        register_thread(
            logger_callback=self.logger_callback,
            stop_event=self.stop_event,
            user_id=self.user_id,
        )
        try:
            asyncio.run(self._execute())
        except Exception as e:
            self.logger_callback(f"[Bot {self.user_id}]: Fatal – {e}")
        finally:
            unregister_thread()
            self.logger_callback(f"[Bot {self.user_id}]: Thread finished.")

    # ── Core async logic ────────────────────────────────────────────────

    async def _execute(self):
        """Isolated Playwright session – one browser per bot instance."""
        from playwright.async_api import async_playwright
        from modules.bypassImageCaptcha import wait_for_captcha
        from modules.dateSelection import (
            select_specific_date,
            select_date_range,
            select_whole_month,
        )

        bot_print(f"[Bot {self.user_id}]: Launching browser...")

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=False)
            page = await browser.new_page()

            try:
                if is_stopped():
                    raise BotStoppedException()

                # ── Login ───────────────────────────────────────────────
                await page.goto(
                    "https://booking.bbdc.sg/#/login?redirect=%2Fhome%2Findex",
                    wait_until="domcontentloaded",
                )

                await page.locator("#input-8").fill(self.user_id)
                await page.locator("#input-15").fill(self.password)

                await page.get_by_role(
                    "button", name="Access To Booking System"
                ).click()

                bot_print(f"[Bot {self.user_id}]: Login submitted")
                await page.wait_for_timeout(5000)

                if is_stopped():
                    raise BotStoppedException()

                # ── Login CAPTCHA ───────────────────────────────────────
                await wait_for_captcha(page)
                await asyncio.sleep(2)

                if is_stopped():
                    raise BotStoppedException()

                # ── Navigate to Booking > Practical ─────────────────────
                await page.locator(
                    "#app > div > div > nav > div.v-navigation-drawer__content > "
                    "div.v-list.v-list.v-sheet.theme--light > div:nth-child(2) > "
                    "div > div.v-list-group__header.v-list-item.v-list-item--link.theme--light"
                ).click()
                await asyncio.sleep(1)

                await page.locator(
                    "#app > div > div > nav > div.v-navigation-drawer__content > "
                    "div.v-list.v-list.v-sheet.theme--light > div:nth-child(2) > "
                    "div > div.v-list-group__items > a:nth-child(2)"
                ).click()
                await asyncio.sleep(1)

                await page.locator(
                    "#app > div > div > main > div > div > "
                    "div.flex.nav-web-view.d-none.d-md-flex > div > "
                    "div.web-view.d-none.d-md-block > div > div > div > "
                    "div > div > div:nth-child(1) > div > div:nth-child(1) > "
                    "div:nth-child(1) > div:nth-child(1) > div > button"
                ).click()
                await asyncio.sleep(2)

                await page.locator(
                    "#app > div.v-dialog__content.v-dialog__content--active > "
                    "div > div > div.InstrutorTypeList > div > div > "
                    "div.v-input__slot > div > div:nth-child(1) > div > div"
                ).click()
                await asyncio.sleep(1)

                await page.get_by_role("button", name="NEXT").click()

                if is_stopped():
                    raise BotStoppedException()

                dc = self.date_config
                bot_print(
                    f"[Bot {self.user_id}]: Starting search – "
                    f"mode: {dc['type']}"
                )

                # ── Date selection ──────────────────────────────────────
                slot_details = None

                if dc["type"] == "specific":
                    slot_details = await select_specific_date(
                        page, dc["dates"][0]
                    )
                elif dc["type"] == "range":
                    start, end = dc["dates"]
                    slot_details = await select_date_range(page, start, end)
                elif dc["type"] == "month":
                    slot_details = await select_whole_month(
                        page, dc["month"], dc["year"]
                    )

                if slot_details:
                    bot_print(
                        f"[Bot {self.user_id}]: Booking completed "
                        f"-> {slot_details}"
                    )

            except BotStoppedException:
                bot_print(f"[Bot {self.user_id}]: Stopped by user.")

            except Exception as e:
                bot_print(f"[Bot {self.user_id}]: Error – {e}")

            finally:
                try:
                    await browser.close()
                except Exception:
                    pass
                bot_print(f"[Bot {self.user_id}]: Browser closed.")
