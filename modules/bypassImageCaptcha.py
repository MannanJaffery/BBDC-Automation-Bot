import asyncio
import base64
import os
import random
from openai import AsyncOpenAI
from modules.bot_logger import bot_print, is_stopped, BotStoppedException

MAX_ATTEMPTS = 3


async def _solve_captcha_image(client: AsyncOpenAI, image_bytes: bytes) -> str:
    """Send a captcha screenshot to gpt-4o-mini and return the extracted text."""
    b64 = base64.b64encode(image_bytes).decode("utf-8")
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
                            "Return only the alphanumeric characters and nothing else."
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
    return response.choices[0].message.content.strip()


async def wait_for_captcha(page):
    """
    Automatically solves the login CAPTCHA using GPT-4o-mini vision.

    1. Waits for the captcha image inside .v-responsive__content.
    2. Screenshots the image element and sends it to the model.
    3. Fills the answer into #input-79 and clicks 'Verify'.
    4. Retries up to MAX_ATTEMPTS times if the captcha is still visible.
    """
    
    client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))

    try:
        captcha_container = page.locator(".v-responsive__content").first
        await captcha_container.wait_for(state="visible", timeout=15000)
        bot_print("[*] Captcha detected. Solving automatically...")

        for attempt in range(1, MAX_ATTEMPTS + 1):
            if is_stopped():
                raise BotStoppedException()

            bot_print(f"[*] Attempt {attempt}/{MAX_ATTEMPTS}: Capturing captcha image...")

            # Screenshot the captcha image element (with smart safety net)
            try:
                image_bytes = await captcha_container.screenshot(timeout=10000)
            except Exception as e:
                if not await captcha_container.is_visible():
                    bot_print("[+] Captcha vanished! Server skipped or accepted previous answer.")
                    return
                else:
                    bot_print(f"[!] Screenshot failed, but captcha is still visible. Retrying... Error: {e}")
                    await asyncio.sleep(2)
                    continue
            

            # Send to GPT-4o-mini for OCR
            captcha_text = await _solve_captcha_image(client, image_bytes)
            bot_print(f"[*] Model returned: {captcha_text}")

            if is_stopped():
                raise BotStoppedException()

            input_field = page.get_by_label("Captcha")
            await input_field.fill("")
            await input_field.fill(captcha_text)
            await page.get_by_role("button", name="Verify").click()

            bot_print("[*] Verify clicked. Waiting up to 8s for server response...")

            # ACTIVELY WAIT FOR CAPTCHA TO DISAPPEAR (Handles slow BBDC servers)
            try:
                await captcha_container.wait_for(state="hidden", timeout=30000)
                bot_print("[+] Captcha solved successfully!")
                await asyncio.sleep(2) # Give the next page a moment to load
                return
            except Exception:
                # If 8 seconds pass and the captcha is STILL on screen, it was a wrong guess
                pass

            if is_stopped():
                raise BotStoppedException()
            


            bot_print(f"[!] Captcha still visible after attempt {attempt}. Refreshing image...")
            # Click the captcha image to trigger a refresh
            await captcha_container.click()
            bot_print("[Captcha]: Clicked image to refresh. Waiting for new image to load...")

            # Wait 2 to 5 seconds for the server to render the new image before the next loop
            refresh_wait = random.uniform(4.0, 5.0)
            await asyncio.sleep(refresh_wait)

        # Exhausted all attempts
        bot_print(f"[!] Failed to solve captcha after {MAX_ATTEMPTS} attempts.")

    except BotStoppedException:
        raise
    except Exception as e:
        bot_print(f"[!] Error during captcha solving: {e}")
