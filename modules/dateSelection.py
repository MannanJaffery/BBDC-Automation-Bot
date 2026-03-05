import re
import os
import time
import base64
import random
import asyncio as _asyncio
import calendar as _cal
from datetime import datetime, date, timedelta
from openai import AsyncOpenAI
from modules.telegramNotifier import send_captcha_alert
from modules.bot_logger import bot_print, is_stopped, BotStoppedException, get_user_id


# ─── Calendar selectors ────────────────────────────────────────────────────────
_MONTH_LIST_SELECTOR = (
    "#app > div > div > main > div > div > "
    "div.flex.nav-web-view.d-none.d-md-flex > div > "
    "div.web-view.d-none.d-md-block > div.row > "
    "div.col-left.col.col-4 > div.calendar > "
    "div.dateList.dateList-web.d-none.d-md-flex"
)

_GRID_SELECTOR = (
    "#app > div > div > main > div > div > "
    "div.flex.nav-web-view.d-none.d-md-flex > div > "
    "div.web-view.d-none.d-md-block > div.row > "
    "div.col-left.col.col-4 > div.calendar > "
    "div.row.calendar-row > div > div"
)

# ─── Slot / Confirmation selectors ─────────────────────────────────────────────
_SLOT_CONTAINER_SELECTOR = (
    "#app > div > div > main > div > div > "
    "div.flex.nav-web-view.d-none.d-md-flex > div > "
    "div.web-view.d-none.d-md-block > div.row > "
    "div.col-mid.col.col-4 > div > "
    "div.sessionContent.sessionContent-web.d-none.d-md-flex"
)

_NEXT_BUTTON_SELECTOR = (
    "#app > div > div > main > div > div > "
    "div.flex.nav-web-view.d-none.d-md-flex > div > "
    "div.web-view.d-none.d-md-block > div.row > "
    "div.col-right.col.col-4 > button"
)

_MONTH_MAP = {
    "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4,
    "MAY": 5, "JUN": 6, "JUL": 7, "AUG": 8,
    "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12,
}

_REVERSE_MONTH_MAP = {v: k for k, v in _MONTH_MAP.items()}


# ─── Calendar interaction ──────────────────────────────────────────────────────

# ── High-level dispatch functions (called from main.py) ────────────────────────
















async def select_specific_date(page, target_date: date):
    """
    Mode 1 – Fixed / Specific Date.
    Uses API response interception to ensure BBDC data is loaded before checking the grid.
    """
    _validate_not_past(target_date)
    iso = target_date.isoformat()
    
    # The specific BBDC API URL you found
    TARGET_API = "**/api/booking/c3practical/listC3PracticalSlotReleased"

    bot_print(f"\n{'=' * 55}")
    bot_print(f"  MODE: Specific Date  |  Target: {iso}")
    bot_print(f"{'=' * 55}")

    while True:
        if is_stopped():
            raise BotStoppedException()
        try:
            bot_print("[Action]: Reloading page and waiting for API...")
            
            # Use expect_response to wait for the actual data from the BBDC server
            async with page.expect_response(TARGET_API, timeout=30000) as response_info:
                # We use default wait (load) instead of domcontentloaded for safety
                await page.reload()
            
            # Ensure the API returned a success (200 OK)
            response = await response_info.value
            if response.status != 200:
                bot_print(f"[Warning]: API returned status {response.status}. Retrying...")
                continue

            # Now navigate to the month if needed
            await _navigate_to_month(page, target_date)

            # Wait for the visual grid to actually appear
            grid = page.locator(_GRID_SELECTOR)
            await grid.wait_for(state="visible", timeout=10000)
            
            # Small "human" pause to let the UI finish rendering the slots
            await _asyncio.sleep(0.5) 

            status, details = await _check_day_in_grid(page, grid, target_date)

            if status == "booked":
                bot_print("[Final]: Logic complete.")
                return details

        except Exception as e:
            bot_print(f"[Error]: Something went wrong during reload/wait: {e}")

        # If not available, error occurred, or no slots → refresh and retry
        delay = random.randint(40, 60)
        bot_print(f"[Checking]: {iso} - Status: Not Available. Retrying in {delay}s...")
        
        await _human_like_idle(page, delay)



async def select_date_range(page, start_date: date, end_date: date):
    """
    Mode 2 – Date Range (must be within a single month).
    Navigates to the month once, scans all dates in the range on the
    current DOM, clicks only the FIRST available date, then exits.
    Refreshes only after the entire range has been checked with no match.
    """
    # ── Validation ──────────────────────────────────────────────────────────
    if start_date.month != end_date.month or start_date.year != end_date.year:
        bot_print("[Error]: Range must be within a single month.")
        raise ValueError("Range must be within a single month.")

    if start_date > end_date:
        bot_print("[Error]: Start date must be before or equal to end date.")
        raise ValueError("Start date must be <= end date.")

    bot_print(f"\n{'=' * 55}")
    bot_print(
        f"  MODE: Date Range  |  "
        f"{start_date.isoformat()} → {end_date.isoformat()}"
    )
    bot_print(f"{'=' * 55}")

    today = date.today()
    # Build the ordered list of candidate dates (skip past dates up-front)
    candidates = []
    current = start_date
    while current <= end_date:
        candidates.append(current)
        current += timedelta(days=1)

    return await _batch_first_available(page, candidates, today, start_date)


async def select_whole_month(page, month: int, year: int):
    """
    Mode 3 – Whole Month.
    Navigates to the month once, scans all days on the current DOM,
    clicks only the FIRST available day, then exits.
    Refreshes only after the entire month has been checked with no match.
    """
    last_day = _cal.monthrange(year, month)[1]
    today = date.today()
    month_label = _format_month_button_label(date(year, month, 1))

    bot_print(f"\n{'=' * 55}")
    bot_print(f"  MODE: Whole Month  |  {month_label}  ({last_day} days)")
    bot_print(f"{'=' * 55}")

    candidates = [date(year, month, d) for d in range(1, last_day + 1)]
    ref_date = date(year, month, 1)

    return await _batch_first_available(page, candidates, today, ref_date)


# ── Batch scanner: single-click, first-match logic ────────────────────────────

# async def _batch_first_available(
#     page, candidates: list[date], today: date, ref_date: date
# ):
#     """
#     Shared engine for Date Range and Whole Month modes.

#     1. Navigate to the month ONCE.
#     2. Iterate *candidates* against the current DOM (no per-date refresh).
#     3. Click the FIRST available date and return immediately.
#     4. If no date was available after a full pass, refresh and repeat.
#     """
#     while True:
#         bot_print("[Action]: Initial Refresh performed.")
#         await _navigate_to_month(page, ref_date)

#         grid = page.locator(_GRID_SELECTOR)
#         await grid.wait_for(state="visible")
#         await page.wait_for_timeout(500)

#         found_any = False
#         for d in candidates:
#             iso = d.isoformat()

#             if d < today:
#                 bot_print(
#                     f"[Checking]: {iso} - "
#                     f"Status: Invalid (Past Date). Skipping."
#                 )
#                 continue

#             result = await _check_day_in_grid(page, grid, d)

#             if result == "booked":
#                 bot_print("[Final]: Logic complete.")
#                 return

#             if result == "no_slots":
#                 # Date was clicked but had no slots – continue to next
#                 bot_print(f"[Checking]: {iso} - No slots. Trying next date...")
#                 found_any = True
#                 continue

#             # "not_available" → continue to next candidate
#             found_any = True

#         # Full pass with no click → refresh and retry
#         delay = random.randint(40, 60)
#         bot_print(
#             f"[Action]: No available date found in this pass. "
#             f"Refreshing in {delay}s..."
#         )
#         await _human_like_idle(page, delay)
#         await page.reload(wait_until="domcontentloaded")



async def _batch_first_available(
    page, candidates: list[date], today: date, ref_date: date
):
    """
    Shared engine for Date Range and Whole Month modes.
    Updated with API-aware reloading to prevent exceptions.
    """
    TARGET_API = "**/api/booking/c3practical/listC3PracticalSlotReleased"

    while True:

        if is_stopped():
            raise BotStoppedException()

        bot_print("[Action]: Reloading and waiting for BBDC slot data...")
        try:
            # We wait for the specific API response that contains the calendar data
            async with page.expect_response(TARGET_API, timeout=30000) as response_info:
                await page.reload() 
            
            # Verify the response was successful
            resp = await response_info.value
            if resp.status != 200:
                bot_print(f"[Warning]: Server returned {resp.status}. Retrying...")
                continue
        except Exception as e:
            bot_print(f"[Error]: Reload/API Timeout: {e}. Retrying...")
            continue

        await _navigate_to_month(page, ref_date)

        grid = page.locator(_GRID_SELECTOR)
        await grid.wait_for(state="visible")
      
        await page.wait_for_timeout(500)

        found_any = False
        for d in candidates:
            iso = d.isoformat()

            if d < today:
                bot_print(f"[Checking]: {iso} - Status: Invalid (Past Date). Skipping.")
                continue

            status, details = await _check_day_in_grid(page, grid, d)

            if status == "booked":
                bot_print("[Final]: Logic complete.")
                return details

            if status == "no_slots":
                bot_print(f"[Checking]: {iso} - No slots. Trying next date...")
                found_any = True
                continue

            found_any = True

        delay = random.randint(40, 60)
        bot_print(
            f"[Action]: No available date found in this pass. "
            f"Waiting {delay}s before next reload..."
        )
        await _human_like_idle(page, delay)






# ── Grid scanner for a single day ─────────────────────────────────────────────

async def _check_day_in_grid(page, grid, target_date: date) -> str:
    """
    Scan <span> elements in *grid* for *target_date.day*.
    If found and available, click it, then run the slot → confirm → captcha
    booking flow.

    Returns:
        "booked"         – full booking flow completed (captcha reached).
        "no_slots"       – date was clicked but no session slots appeared.
        "not_available"  – the date is disabled or missing in the grid.
    """
    target_day = str(target_date.day)
    iso = target_date.isoformat()

    spans = grid.locator("span")
    count = await spans.count()

    for i in range(count):
        span = spans.nth(i)
        text = (await span.text_content() or "").strip()

        if not text or not text.isdigit() or text != target_day:
            continue

        classes = (await span.get_attribute("class")) or ""

        if "disabled-text" in classes:
            bot_print(f"[Checking]: {iso} - Status: Not Available.")
            return "not_available", None

        # Available!
        bot_print(f"[Checking]: {iso} - Status: Match Found! Clicking and exiting loop.")
        await span.click()
        bot_print(f"[Action]: Clicked date {iso}")

        # Attempt to book a slot on this date
        status, details = await _book_slot_and_confirm(page, target_date)
        return status, details  # ("booked", details) or ("no_slots", None)

    # Day number not present in the grid at all
    bot_print(f"[Checking]: {iso} - Status: Not Available.")
    return "not_available", None


# ── Slot selection → Confirmation → Captcha ───────────────────────────────────

async def _book_slot_and_confirm(page, booked_date: date = None) -> str:
    """
    After a date has been clicked:
      1. Look for .sessionCard inside the slot container.
      2. Click the first available slot.
      3. Click the NEXT button.
      4. Click CONFIRM in the pop-up.
      5. Pause for manual captcha resolution.

    Returns:
        "booked"    – the full flow completed (captcha screen reached).
        "no_slots"  – no .sessionCard was found for this date.
    """
    # 1. Wait briefly for the slot container to render
    await page.wait_for_timeout(1500)

    slot_container = page.locator(_SLOT_CONTAINER_SELECTOR)
    try:
        await slot_container.wait_for(state="visible", timeout=5000)
    except Exception:
        bot_print("[Error]: No slots available for this date.")
        return "no_slots", None

    # 2. Find .sessionCard elements
    cards = slot_container.locator(".sessionCard")
    card_count = await cards.count()

    if card_count == 0:
        bot_print("[Error]: No slots available for this date.")
        return "no_slots", None

    # Click the first available session card & capture its text
    first_card = cards.first
    session_text = (await first_card.text_content() or "").strip()
    await first_card.click()
    bot_print(f"[Action]: Slot found. Session: {session_text}")

    # 3. Wait for UI to update, then click the NEXT button
    await page.wait_for_timeout(1000)

    next_btn = page.locator(_NEXT_BUTTON_SELECTOR)
    await next_btn.wait_for(state="visible", timeout=5000)
    await next_btn.click()
    bot_print("[Action]: NEXT button clicked. Proceeding to confirmation.")

    # 4. Click CONFIRM in the confirmation pop-up
    await page.wait_for_timeout(1000)
    confirm_btn = page.get_by_role("button", name="CONFIRM")
    await confirm_btn.wait_for(state="visible", timeout=5000)
    await confirm_btn.click()
    bot_print("[Action]: CONFIRM button clicked.")

    # ── Build slot details string for caller / Telegram ─────────────────
    date_str = booked_date.strftime("%d %B %Y") if booked_date else "Unknown date"
    locked_slot_details = f"{date_str} | {session_text}" if session_text else date_str
    bot_print(f"[Info]: Slot locked → {locked_slot_details}")

    # ── Send Telegram alert NOW (after CONFIRM, before CAPTCHA blocks) ──
    send_captcha_alert(locked_slot_details, user_id=get_user_id() or "")

    # 5. Pause for captcha – wait for manual resolution
    bot_print("[Status]: Captcha detected. Waiting for automated second captcha while booking")
    await _wait_for_booking_captcha(page)

    bot_print("[Status]: Captcha resolved. Booking flow complete.")
    return "booked", locked_slot_details


async def _wait_for_booking_captcha(page):
    """
    Automatically solves the booking CAPTCHA modal using GPT-4o-mini vision.

    1. Waits for the captcha dialog to appear.
    2. Screenshots the captcha image and sends it to GPT-4o-mini.
    3. Fills the answer into #input-256 and clicks CONFIRM.
    4. Retries up to 3 times, clicking the image to refresh between attempts.
    """
    MAX_ATTEMPTS = 3

    # _CAPTCHA_IMG_CONTAINER = ("#app > div:nth-child(6) > div > div > div:nth-child(2) > div > div.v-responsive__content"
    # )

    client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))

    top_dialog = page.locator(".v-dialog--active").last
    captcha_div = top_dialog.locator(".v-responsive__content")

    bot_print("[Captcha]: Waiting for top-most captcha popup...")
    # Wait for the captcha dialog to appear
    try:
        # await page.locator(".v-dialog__content--active").wait_for(    #this is wrong currently
        #     state="visible", timeout=10000
        # )

        await captcha_div.wait_for(state="visible", timeout=10000)

        await _asyncio.sleep(1)

    except Exception:
        bot_print("Second Captcha not found")
        return

    for attempt in range(1, MAX_ATTEMPTS + 1):

        if is_stopped():
            raise BotStoppedException()

        bot_print(f"[Captcha]: Attempt {attempt}/{MAX_ATTEMPTS} – capturing image...")

        # The captcha is rendered directly in this div (no <img> inside)

        # Screenshot the div itself
        image_bytes = await captcha_div.screenshot()
        b64 = base64.b64encode(image_bytes).decode("utf-8")

        if is_stopped():
            raise BotStoppedException()

        # Send to GPT-4o-mini for OCR
        bot_print("[Captcha]: Sending image to AI model...")
        response = await client.chat.completions.create(
            model="gpt-5-mini",
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": (
                                "Extract the alphanumeric (case sensitive) text from this image.Be very sure about it, it should be exact "
                                "Return only the text and nothing else."
                            ),
                        },
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/png;base64,{b64}",
                            },
                        },
                    ],
                }
            ],
        )
        captcha_text = response.choices[0].message.content.strip()
        bot_print(f"[Captcha]: Model returned: {captcha_text}")

        if is_stopped():
            raise BotStoppedException()

        # Fill the answer and click CONFIRM
        input_field = top_dialog.get_by_label("Captcha")
        await input_field.fill("")
        await input_field.fill(captcha_text)
        await _asyncio.sleep(3)
        await top_dialog.get_by_role("button", name="CONFIRM").click()

        bot_print("[Captcha]: CONFIRM clicked for the second captcha. Checking result...")

        # Wait for the page to react
        await _asyncio.sleep(5)

        if is_stopped():
            raise BotStoppedException()

        # Check if the dialog has disappeared (success)
        if not await captcha_div.is_visible():
            bot_print("[Captcha Second]: Solved successfully and not visible now!")
            await _asyncio.sleep(5) #waiting here just in case
            # --- FINAL SUCCESS POP-UP HANDLER ---
            bot_print("[Final]: Captcha accepted. Waiting for the Success Pop-up...")

            try:
                # 1. Target the only active dialog remaining
                success_dialog = page.locator(".v-dialog--active").last
                
                # 2. Wait for the 'CLOSE' button to appear (it usually takes a second for the server to reply)
                # We use a 10s timeout to account for server lag after the captcha
                close_btn = success_dialog.get_by_role("button", name="CLOSE").first
                await close_btn.wait_for(state="visible", timeout=10000)
                
                bot_print("[Final]: Success Pop-up in wich we have to close confirmed. Clicking CLOSE to finish.")
                
                # 3. Click the button and wait for the dialog to disappear
                await close_btn.click()
                await success_dialog.wait_for(state="hidden", timeout=5000)
                
                # 4. Final safety sleep: Let the page refresh/redirect before killing the browser
                bot_print("[Final]: Booking finalized. Waiting for page refresh...")
                await _asyncio.sleep(5) 

                bot_print("now returning after closing the last dialog box")
                await _asyncio.sleep(5) #last wait
                return

            except Exception as e:
                bot_print(f"[Warning]: The final CLOSE pop-up didn't appear as expected: {e}")
                # Always take a screenshot if the final step fails
                await page.screenshot(path="final_step_debug.png")
                return

        # Still visible – click the captcha div to refresh it, then retry
        bot_print(f"[Captcha Second]: Still visible after attempt {attempt}. Refreshing captcha...")
        await captcha_div.click()
        await _asyncio.sleep(1.5)

    bot_print(f"[Captcha Second]: Failed to solve after {MAX_ATTEMPTS} attempts.")


# ── Human-like idle behaviour (booking page only) ─────────────────────────────

async def _human_like_idle(page, total_seconds: int):
    """
    Fill *total_seconds* of idle time with gentle, randomised scrolls
    and tiny mouse drifts so the wait period looks like a human casually
    watching the page.  No elements are clicked or interacted with.
    """
    viewport = page.viewport_size or {"width": 1280, "height": 720}
    vw, vh = viewport["width"], viewport["height"]
    margin = 80
    # Start the cursor somewhere near the centre
    cx = vw // 2 + random.randint(-60, 60)
    cy = vh // 2 + random.randint(-40, 40)

    # 1-2 gentle scroll actions + 2-4 small mouse drifts
    actions: list[str] = (
        ["scroll"] * random.randint(1, 2)
        + ["mouse"] * random.randint(2, 4)
    )
    random.shuffle(actions)

    # Distribute total wait time into random gaps around the actions
    num_gaps = len(actions) + 1
    weights = [random.uniform(0.5, 1.5) for _ in range(num_gaps)]
    total_w = sum(weights)
    gaps = [w / total_w * total_seconds for w in weights]

    for idx, action in enumerate(actions):
        if is_stopped():
            return
        # --- idle gap before this action ---
        await _asyncio.sleep(gaps[idx])

        if action == "scroll":
            scroll_px = random.randint(80, 200)
            steps = random.randint(3, 6)
            step_size = scroll_px // steps

            # Slowly scroll down
            for _ in range(steps):
                await page.mouse.wheel(0, step_size)
                await _asyncio.sleep(random.uniform(0.08, 0.25))

            # Small pause at the bottom
            await _asyncio.sleep(random.uniform(0.4, 1.2))

            # Slowly scroll back up
            for _ in range(steps):
                await page.mouse.wheel(0, -step_size)
                await _asyncio.sleep(random.uniform(0.08, 0.25))

        elif action == "mouse":
            # 2-4 tiny, slow cursor movements
            for _ in range(random.randint(2, 4)):
                cx = max(margin, min(vw - margin,
                                     cx + random.randint(-45, 45)))
                cy = max(margin, min(vh - margin,
                                     cy + random.randint(-35, 35)))
                await page.mouse.move(
                    cx, cy, steps=random.randint(6, 15)
                )
                await _asyncio.sleep(random.uniform(0.25, 0.7))

    # --- remaining gap after the last action ---
    await _asyncio.sleep(gaps[-1])


# ── Helpers ────────────────────────────────────────────────────────────────────

def _validate_not_past(d: date):
    """Raise if the date is in the past."""
    if d < date.today():
        raise ValueError(
            f"[Error]: {d.isoformat()} is in the past. "
            f"All dates must satisfy Date >= Today."
        )


def _format_month_button_label(target_date: date) -> str:
    """
    Convert a date to the button-label format used by the calendar UI.
    e.g.  date(2026, 9, 15)  →  "SEP'26"
    """
    abbr = _REVERSE_MONTH_MAP[target_date.month]
    short_year = str(target_date.year)[-2:]
    return f"{abbr}'{short_year}"


async def _navigate_to_month(page, target_date: date):
    """
    Wait for the month-list bar to render, then click the button whose
    label matches the target month/year (e.g. "SEP'26").

    If the month button is not present, refresh the page with a random
    10-30 s delay and keep retrying indefinitely until it appears.
    """
    target_label = _format_month_button_label(target_date)

    while True:
        if is_stopped():
            raise BotStoppedException()
        bot_print(f"[Action]: Navigating to Month: {target_label}")

        month_list = page.locator(_MONTH_LIST_SELECTOR)
        await month_list.wait_for(state="visible")

        buttons = month_list.locator("button")
        count = await buttons.count()

        for i in range(count):
            btn = buttons.nth(i)
            btn_text = (await btn.text_content() or "").strip().upper()

            if btn_text == target_label:
                await btn.click()
                bot_print(f"[Action]: Month button clicked: {target_label}")
                await page.wait_for_timeout(800)
                return

        # Month not listed yet → refresh and retry
        delay = random.randint(40, 60)
        bot_print(
            f"[Checking]: Month '{target_label}' not available yet. "
            f"Refreshing in {delay}s..."
        )
        await _human_like_idle(page, delay)
        await page.reload(wait_until="domcontentloaded")


# ── Legacy wrapper (kept for backward compatibility) ───────────────────────────

async def select_calendar_date(page, target_date: date):
    """Thin wrapper – delegates to select_specific_date."""
    await select_specific_date(page, target_date)


# ─── Console-based date input ─────────────────────────────────────────────────

def get_date_selection():
    """
    Presents 3 options to the user and collects validated date input.
    Returns a dict with the selection type and parsed date(s).

    Returns:
        dict with keys:
            - "type": "specific" | "range" | "month"
            - "dates": list of date objects (for specific/range) or None
            - "month": int (1-12) or None
            - "year": int or None
    """
    bot_print("\n" + "=" * 50)
    bot_print("  DATE SELECTION FOR BOOKING")
    bot_print("=" * 50)
    bot_print("  1. Specific Date")
    bot_print("  2. Date Range")
    bot_print("  3. Whole Month")
    bot_print("=" * 50)

    while True:
        choice = input("\nSelect an option (1/2/3): ").strip()
        if choice in ("1", "2", "3"):
            break
        bot_print("[!] Invalid choice. Please enter 1, 2, or 3.")

    if choice == "1":
        return _get_specific_date()
    elif choice == "2":
        return _get_date_range()
    else:
        return _get_whole_month()


def _get_specific_date():
    """
    Asks for a specific date in DD/MM format (assumes current year).
    """
    current_year = datetime.now().year

    while True:
        raw = input("\nEnter the date (DD/MM): ").strip()
        if not re.match(r"^\d{2}/\d{2}$", raw):
            bot_print("[!] Invalid format. Please use DD/MM (e.g. 05/03)")
            continue

        day_str, month_str = raw.split("/")
        try:
            d = date(current_year, int(month_str), int(day_str))
        except ValueError:
            bot_print("[!] Invalid date. Please check the day/month values.")
            continue

        if d < date.today():
            bot_print("[!] Date is in the past. Please enter a future date.")
            continue

        bot_print(f"[+] Selected date: {d.strftime('%d %B %Y')}")
        return {
            "type": "specific",
            "dates": [d],
            "month": None,
            "year": None,
        }


def _get_date_range():
    """
    Asks for a date range in DD/MM-DD/MM format (assumes current year).
    """
    current_year = datetime.now().year

    while True:
        raw = input("\nEnter the date range (DD/MM-DD/MM): ").strip()
        if not re.match(r"^\d{2}/\d{2}-\d{2}/\d{2}$", raw):
            bot_print("[!] Invalid format. Please use DD/MM-DD/MM (e.g. 01/03-15/03)")
            continue

        start_str, end_str = raw.split("-")
        s_day, s_month = start_str.split("/")
        e_day, e_month = end_str.split("/")

        try:
            start_date = date(current_year, int(s_month), int(s_day))
            end_date = date(current_year, int(e_month), int(e_day))
        except ValueError:
            bot_print("[!] Invalid date(s). Please check the day/month values.")
            continue

        if start_date > end_date:
            bot_print("[!] Start date must be before or equal to end date.")
            continue

        if end_date < date.today():
            bot_print("[!] Date range is in the past. Please enter future dates.")
            continue

        bot_print(f"[+] Selected range: {start_date.strftime('%d %B %Y')} → {end_date.strftime('%d %B %Y')}")
        return {
            "type": "range",
            "dates": [start_date, end_date],
            "month": None,
            "year": None,
        }


def _get_whole_month():
    """
    Asks for a month (MM/YYYY format).
    """
    while True:
        raw = input("\nEnter the month (MM/YYYY): ").strip()
        if not re.match(r"^\d{2}/\d{4}$", raw):
            bot_print("[!] Invalid format. Please use MM/YYYY (e.g. 03/2026)")
            continue

        month_str, year_str = raw.split("/")
        month_val = int(month_str)
        year_val = int(year_str)

        if month_val < 1 or month_val > 12:
            bot_print("[!] Month must be between 01 and 12.")
            continue

        # Check it's not entirely in the past
        today = date.today()
        if year_val < today.year or (year_val == today.year and month_val < today.month):
            bot_print("[!] That month is in the past. Please enter a current or future month.")
            continue

        month_name = date(year_val, month_val, 1).strftime("%B %Y")
        bot_print(f"[+] Selected month: {month_name}")
        return {
            "type": "month",
            "dates": None,
            "month": month_val,
            "year": year_val,
        }
