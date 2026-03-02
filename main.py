import asyncio
from playwright.async_api import async_playwright
from dotenv import load_dotenv
import time
from modules.bypassImageCaptcha import wait_for_captcha
from modules.dateSelection import (
    get_date_selection,
    select_specific_date,
    select_date_range,
    select_whole_month,
)
import os


async def main():
    load_dotenv()

    user_id = os.getenv("ID")
    password = os.getenv("PASSWORD")

    if not user_id or not password:
        raise ValueError("ID or PASSWORD not set in .env")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        page = await browser.new_page()

        await page.goto(
            "https://booking.bbdc.sg/#/login?redirect=%2Fhome%2Findex",
            wait_until="domcontentloaded"
        )
        
        await page.locator("#input-8").fill(user_id)
        await page.locator("#input-15").fill(password)

        await page.get_by_role(
            "button",
            name="Access To Booking System"
        ).click()

        print("Login submitted successfully")
        await page.wait_for_timeout(5000)

        # Wait for user to manually solve captcha
        await wait_for_captcha(page)
        time.sleep(2)
        await page.locator("#app > div > div > nav > div.v-navigation-drawer__content > div.v-list.v-list.v-sheet.theme--light > div:nth-child(2) > div > div.v-list-group__header.v-list-item.v-list-item--link.theme--light").click() #booking toggel in the sidebar
        time.sleep(1)
        await page.locator("#app > div > div > nav > div.v-navigation-drawer__content > div.v-list.v-list.v-sheet.theme--light > div:nth-child(2) > div > div.v-list-group__items > a:nth-child(2)").click() #practical button in the sidebar
        time.sleep(1)
        await page.locator("#app > div > div > main > div > div > div.flex.nav-web-view.d-none.d-md-flex > div > div.web-view.d-none.d-md-block > div > div > div > div > div > div:nth-child(1) > div > div:nth-child(1) > div:nth-child(1) > div:nth-child(1) > div > button").click() #book slot button (first one)
        time.sleep(2)
        await page.locator("#app > div.v-dialog__content.v-dialog__content--active > div > div > div.InstrutorTypeList > div > div > div.v-input__slot > div > div:nth-child(1) > div > div").click() #radio button without fixed instructor
        time.sleep(1)
        await page.get_by_role("button", name="NEXT").click()
        
        # Ask user for date preference in console
        date_config = get_date_selection()
        print(f"\n[*] Date config: {date_config}")

        # Select the date(s) on the calendar
        if date_config["type"] == "specific":
            slot_details = await select_specific_date(page, date_config["dates"][0])

        elif date_config["type"] == "range":
            start, end = date_config["dates"]
            slot_details = await select_date_range(page, start, end)

        elif date_config["type"] == "month":
            slot_details = await select_whole_month(
                page, date_config["month"], date_config["year"]
            )

        if slot_details:
            print(f"[Main]: Booking completed → {slot_details}")


if __name__ == "__main__":
    asyncio.run(main())
