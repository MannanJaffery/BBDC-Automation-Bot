# BBDC Booking Assistant

A Python automation tool that watches the BBDC practical-lesson booking calendar for open slots that match your preferred dates and books one for you. It runs from the command line or from a desktop GUI that manages several independent bots at once, and it sends a Telegram alert the moment a slot is secured.

![Python](https://img.shields.io/badge/Python-3.12-0E374E?style=flat-square&logo=python&logoColor=white)
![Playwright](https://img.shields.io/badge/Playwright-0E374E?style=flat-square&logo=playwright&logoColor=white)
![asyncio](https://img.shields.io/badge/asyncio-0E374E?style=flat-square)
![Tkinter](https://img.shields.io/badge/Tkinter-GUI-0E374E?style=flat-square)
![OpenAI](https://img.shields.io/badge/OpenAI_vision-0E374E?style=flat-square&logo=openai&logoColor=white)
![Telegram](https://img.shields.io/badge/Telegram-alerts-0E374E?style=flat-square&logo=telegram&logoColor=white)

## Why it exists

Practical-lesson slots at BBDC appear in small numbers and are taken within moments, so checking by hand means refreshing a calendar all day. This project automates that routine: log in, reach the booking calendar, check it on a loop for the dates you care about, and hand the final step back to you.

## Features

- **Flexible date targeting**: look for one or more specific dates, a date range, or a whole month. Past dates are rejected when you enter them.
- **Multiple bots at once**: the GUI launches any number of bots, each with its own login, date preferences, browser and log panel, and lets you stop each one independently.
- **Isolated execution**: every bot runs in its own thread with its own asyncio event loop and Playwright browser session, so one failing bot never affects another.
- **Automatic login CAPTCHA handling**: the login CAPTCHA image is read with an OpenAI vision model, with up to three attempts before the bot stops.
- **Human in the loop for the final step**: when a slot is secured, the bot stops at the booking-confirmation CAPTCHA and sends a one-time Telegram message so you can finish the booking yourself.
- **Safety stops**: the bot ends immediately if the site asks for an OTP, and it ends cleanly when you press stop or after a booking is secured.
- **Session recovery**: if the site signs the session out, the bot detects it, waits five minutes and then logs back in instead of failing.
- **Thread-aware logging**: a small logger routes each bot's messages to its own callback (a GUI panel or the terminal) and exposes a per-thread stop signal.

## How it works

```text
main.py (CLI)  ─┐
                ├─►  BookingBot (modules/bot_worker.py)
gui_manager.py ─┘        │   one thread + one asyncio loop + one Playwright browser per bot
 (Tkinter, N bots)       │
                         ├─ login  ─►  OTP check (stop)  ─►  login CAPTCHA (OpenAI vision)
                         ├─ Booking ► Practical ► book a slot ► calendar
                         ├─ dateSelection.py: specific date | range | whole month
                         │     reads the calendar's availability data, finds the first match
                         ├─ book the slot ─► booking CAPTCHA ─► Telegram alert (manual step)
                         └─ bot_logger.py: per-thread logging and stop signal
```

| File | Responsibility |
| --- | --- |
| `main.py` | Command-line entry point; asks for your date preference and runs one bot |
| `gui_manager.py` | Tkinter app that launches, monitors and stops several bots |
| `modules/bot_worker.py` | `BookingBot`: the login, navigation and booking flow for one account |
| `modules/dateSelection.py` | Date and range selection, calendar checks and slot booking |
| `modules/bypassImageCaptcha.py` | Reads the login CAPTCHA image with a vision model |
| `modules/telegramNotifier.py` | One-shot Telegram alert when a slot is secured |
| `modules/bot_logger.py` | Per-thread logging and stop signalling |

## Getting started

**Prerequisites:** Python 3.12 and a BBDC account.

```bash
git clone https://github.com/MannanJaffery/BBDC-Automation-Bot.git
cd BBDC-Automation-Bot
python -m venv venv && venv\Scripts\activate     # source venv/bin/activate on macOS/Linux
pip install -r requirements.txt
playwright install chromium
cp .env.example .env                               # then fill in your values
```

| Variable | Purpose |
| --- | --- |
| `ID`, `PASSWORD` | Your BBDC login (used by the command-line mode; the GUI asks for them per bot) |
| `OPENAI_API_KEY` | Used to read the login CAPTCHA |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_CHAT_ID` | Optional: where the "slot secured" alert is sent |

**Command line**

```bash
python main.py
```

**Desktop GUI (several bots)**

```bash
python gui_manager.py
```

## Responsible use

This is a personal automation project built to learn browser automation, concurrency and resilient flows. It is not affiliated with BBDC. Use it only on your own account, keep the polling gentle, and check that your use is consistent with BBDC's terms of service. Never commit your `.env` file; credentials belong in environment variables only.

## Roadmap

- Replace the long CSS selectors with stable locators and add a health check for when the site's layout changes.
- Add unit tests for the date-selection logic.
- Package as a single executable for the GUI.

## Author

Built by **Mannan Jaffery**: [Portfolio](https://mannan.is-a.dev) · [LinkedIn](https://www.linkedin.com/in/mannan-jaffery) · [GitHub](https://github.com/MannanJaffery)
