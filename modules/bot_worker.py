"""
Bot Worker – BookingBot class for isolated, threaded execution.
───────────────────────────────────────────────────────────────
Each BookingBot instance encapsulates credentials, search config,
a logger_callback, and a stop signal.  Designed to run in its own
thread with its own asyncio event loop and Playwright browser.

Usage (GUI):
    bot = BookingBot(
        user_id="YOUR_LOGIN_ID",
        password="YOUR_PASSWORD",
        date_config={"type": "specific", "dates": [date(2026,3,15)], ...},
        logger_callback=log_queue.put,
        stop_event=threading.Event(),
    )
    threading.Thread(target=bot.run, daemon=True).start()

Usage (Standalone):
    bot = BookingBot(
        user_id="YOUR_LOGIN_ID",
        password="YOUR_PASSWORD",
        date_config=config,
        logger_callback=print,
    )
    bot.run()
"""






import asyncio
import time
import random
import threading
from dotenv import load_dotenv
from modules.bot_logger import (
    register_thread,
    unregister_thread,
    bot_print,
    is_stopped,
    BotStoppedException,
    SessionKickedException,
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

    # Modern Chrome User-Agents for anti-detection rotation
    _USER_AGENTS = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    ]

    async def _execute(self):
        """Isolated Playwright session – one browser per bot instance."""
        from playwright.async_api import async_playwright
        from playwright_stealth import Stealth
        from modules.bypassImageCaptcha import wait_for_captcha
        from modules.dateSelection import (
            select_specific_date,
            select_date_range,
            select_whole_month,
        )

        stealth = Stealth()

        while not is_stopped():
            bot_print(f"[Bot {self.user_id}]: Launching browser...")

            try:
                async with async_playwright() as p:
                    browser = await p.chromium.launch(headless=False)
                    context = await browser.new_context(
                        user_agent=random.choice(self._USER_AGENTS),
                        viewport=None,
                        device_scale_factor=1,
                    )
                    page = await context.new_page()
                    await stealth.apply_stealth_async(page)

                    try:
                        if is_stopped():
                            raise BotStoppedException()

                        # ── Login ───────────────────────────────────────────────
                        await page.goto(
                            "https://booking.bbdc.sg/#/login?redirect=%2Fhome%2Findex",
                            wait_until="domcontentloaded",
                        )

                        await asyncio.sleep(5) 

                        await page.locator("#input-8").fill(self.user_id)
                        await page.locator("#input-15").fill(self.password)

                        await page.get_by_role(
                            "button", name="Access To Booking System"
                        ).click(position={"x": random.randint(3, 10), "y": random.randint(3, 10)})

                        bot_print(f"[Bot {self.user_id}]: Login submitted")

                        # ── OTP Kill-Switch ─────────────────────────────────────
                        try:
                            await page.wait_for_selector('text="OTP"', timeout=3000)
                            bot_print(f"[Bot {self.user_id}]: OTP detected. Stopping bot.")
                            raise BotStoppedException()
                        except BotStoppedException:
                            raise
                        except Exception:
                            pass  # No OTP – continue to captcha

                        if is_stopped():
                            raise BotStoppedException()

                        # ── Login CAPTCHA ───────────────────────────────────────
                        await wait_for_captcha(page)


                        if is_stopped():
                            raise BotStoppedException()

                        # ── Navigate to Booking > Practical ─────────────────────

                        #booking 
                        await page.locator("#app > div.v-application--wrap > div > nav > div.v-navigation-drawer__content > div.v-list.v-list.v-sheet.theme--light > div:nth-child(2) > div"
                        ).click(position={"x": random.randint(3, 10), "y": random.randint(3, 10)})

                        await page.wait_for_timeout(1000)

                        #practical
                        await page.locator(
                            "#app > div > div > nav > div.v-navigation-drawer__content > "
                            "div.v-list.v-list.v-sheet.theme--light > div:nth-child(2) > "
                            "div > div.v-list-group__items > a:nth-child(2)"
                        ).click(position={"x": random.randint(3, 10), "y": random.randint(3, 10)})
                        await page.wait_for_timeout(2000)


                        #book slot
                        await page.locator(
                            "#app > div.v-application--wrap > div > main > div > div > div.flex.nav-web-view.d-none.d-md-flex > div > div.web-view.d-none.d-md-block > div > div > div > div > div > div:nth-child(1) > div > div:nth-child(1) > div:nth-child(1) > div:nth-child(1) > div > button > span"
                        ).click(position={"x": random.randint(3, 10), "y": random.randint(3, 10)})
                        await page.wait_for_timeout(10000)


                        #book without a fixed instructor (radio button)
                        _RADIO_SELECTOR = (
                            "#app > div.v-dialog__content.v-dialog__content--active > div > div > "
                            "div.InstrutorTypeList > div > div > div.v-input__slot > div > "
                            "div:nth-child(1) > div > div"
                        )
                        _RADIO_ACTIVE_SELECTOR = (
                            "#app > div.v-dialog__content.v-dialog__content--active > div > div > "
                            "div.InstrutorTypeList > div > div > div.v-input__slot > div > "
                            "div.v-radio.theme--light.v-item--active > div > div"
                        )

                        await page.wait_for_timeout(1000)
                        radio_btn = page.get_by_text("Book without fixed instructor")
                        await radio_btn.wait_for(state="visible", timeout=10000)
                        await radio_btn.click(force=True)
                        await page.wait_for_timeout(500)

                        # Verify the radio is now active; re-click if not
                        active_radio = page.locator(_RADIO_ACTIVE_SELECTOR)
                        if not await active_radio.is_visible():
                            bot_print(f"[Bot {self.user_id}]: Re-clicking radio to ensure selection...")
                            await radio_btn.click(force=True)
                            await page.wait_for_timeout(500)

                        #next button after it becomes available
                        next_btn = page.get_by_role("button", name="NEXT")
                        await next_btn.wait_for(state="visible", timeout=10000)

                        # Wait until NEXT button is enabled (not disabled/loading)
                        await page.wait_for_function(
                            """() => {
                                const buttons = [...document.querySelectorAll('button')];
                                const next = buttons.find(b => b.textContent.trim().includes('NEXT'));
                                return next && !next.disabled
                                    && !next.classList.contains('v-btn--disabled')
                                    && !next.classList.contains('v-btn--loading');
                            }""",
                            timeout=10000,
                        )

                        bot_print(f"[Bot {self.user_id}]: Clicking NEXT...")

                        # Click NEXT and wait for the API response that loads the calendar
                        CALENDAR_API = "**/api/booking/c3practical/listC3PracticalSlotReleased"
                        try:
                            async with page.expect_response(CALENDAR_API, timeout=30000) as resp_info:
                                await next_btn.click(position={"x": random.randint(3, 10), "y": random.randint(3, 10)})
                            response = await resp_info.value
                            bot_print(f"[Bot {self.user_id}]: Calendar API responded (status {response.status})")
                        except Exception:
                            # If the specific API isn't called, fall back to networkidle
                            bot_print(f"[Bot {self.user_id}]: Waiting for page to settle...")
                            await page.wait_for_load_state("networkidle")

                        # Wait for the calendar page elements to confirm navigation succeeded
                        calendar_selector = (
                            "#app > div > div > main > div > div > "
                            "div.flex.nav-web-view.d-none.d-md-flex > div > "
                            "div.web-view.d-none.d-md-block > div.row"
                        )
                        await page.locator(calendar_selector).wait_for(state="visible", timeout=15000)
                        await page.wait_for_timeout(1000)
                        bot_print(f"[Bot {self.user_id}]: Calendar page loaded.")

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
                            raise BotStoppedException("Booking secured safely. Terminating this bot's thread.")

                    except SessionKickedException:
                        raise

                    except BotStoppedException:
                        raise

                    except Exception as e:
                        bot_print(f"[Bot {self.user_id}]: Error – {e}")

                    finally:
                        try:
                            await browser.close()
                        except Exception:
                            pass
                        bot_print(f"[Bot {self.user_id}]: Browser closed.")

            except SessionKickedException:
                bot_print(
                    f"[Bot {self.user_id}]: Kicked to login. "
                    "Waiting 5 mins to clear WAF..."
                )
                await asyncio.sleep(300)
                continue

            except BotStoppedException:
                bot_print(f"[Bot {self.user_id}]: Stopped by user.")
                break

            except Exception as e:
                bot_print(f"[Bot {self.user_id}]: Error – {e}")
                break
