import asyncio


async def wait_for_captcha(page):
    """
    Waits for the user to manually solve the captcha and submit it.
    Detects completion by waiting for the captcha container or login page to disappear.
    """
    print("[*] Captcha detected. Please solve it manually in the browser...")

    # Wait until the captcha container is no longer visible (i.e. user solved & submitted)
    try:
        await page.locator(".v-responsive__content").first.wait_for(state="visible", timeout=15000)
        print("[*] Waiting for you to solve the captcha...")

        # Poll until the captcha is gone (user solved it) or URL changes
        while True:
            captcha_visible = await page.locator(".v-responsive__content").first.is_visible()
            if not captcha_visible:
                print("[+] Captcha solved! Continuing...")
                break
            await asyncio.sleep(1)
    except Exception as e:
        print(f"[!] Error while waiting for captcha: {e}")
