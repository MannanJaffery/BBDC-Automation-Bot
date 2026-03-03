"""
BBDC Booking Bot – Standalone CLI Mode
───────────────────────────────────────
Runs a single bot from the terminal using .env credentials.
Uses the BookingBot class for the same execution path as the GUI.
"""

from dotenv import load_dotenv
from modules.dateSelection import get_date_selection
from modules.bot_worker import BookingBot
import os


def main():
    load_dotenv()

    user_id = os.getenv("ID")
    password = os.getenv("PASSWORD")

    if not user_id or not password:
        raise ValueError("ID or PASSWORD not set in .env")

    # Ask user for date preference in console
    date_config = get_date_selection()
    print(f"\n[*] Date config: {date_config}")

    # Create and run the bot (blocks until complete)
    bot = BookingBot(
        user_id=user_id,
        password=password,
        date_config=date_config,
        logger_callback=print,
    )
    bot.run()


if __name__ == "__main__":
    main()
