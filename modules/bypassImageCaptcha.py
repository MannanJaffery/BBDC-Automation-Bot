import asyncio
from modules.bot_logger import bot_print, is_stopped, BotStoppedException


async def wait_for_captcha(page):
    """
    Waits for the user to manually solve the captcha and submit it.
    Detects completion by waiting for the captcha container or login page to disappear.
    """
    bot_print("[*] Captcha detected. Please solve it manually in the browser...")

    # Wait until the captcha container is no longer visible (i.e. user solved & submitted)
    try:
        await page.locator(".v-responsive__content").first.wait_for(state="visible", timeout=15000)
        bot_print("[*] Waiting for you to solve the captcha...")

        # Poll until the captcha is gone (user solved it) or URL changes
        while True:
            if is_stopped():
                raise BotStoppedException()
            captcha_visible = await page.locator(".v-responsive__content").first.is_visible()
            if not captcha_visible:
                bot_print("[+] Captcha solved! Continuing...")
                break
            await asyncio.sleep(1)
    except Exception as e:
        bot_print(f"[!] Error while waiting for captcha: {e}")
