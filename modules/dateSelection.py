import re
from datetime import datetime, date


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
    print("\n" + "=" * 50)
    print("  DATE SELECTION FOR BOOKING")
    print("=" * 50)
    print("  1. Specific Date")
    print("  2. Date Range")
    print("  3. Whole Month")
    print("=" * 50)

    while True:
        choice = input("\nSelect an option (1/2/3): ").strip()
        if choice in ("1", "2", "3"):
            break
        print("[!] Invalid choice. Please enter 1, 2, or 3.")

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
            print("[!] Invalid format. Please use DD/MM (e.g. 05/03)")
            continue

        day_str, month_str = raw.split("/")
        try:
            d = date(current_year, int(month_str), int(day_str))
        except ValueError:
            print("[!] Invalid date. Please check the day/month values.")
            continue

        if d < date.today():
            print("[!] Date is in the past. Please enter a future date.")
            continue

        print(f"[+] Selected date: {d.strftime('%d %B %Y')}")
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
            print("[!] Invalid format. Please use DD/MM-DD/MM (e.g. 01/03-15/03)")
            continue

        start_str, end_str = raw.split("-")
        s_day, s_month = start_str.split("/")
        e_day, e_month = end_str.split("/")

        try:
            start_date = date(current_year, int(s_month), int(s_day))
            end_date = date(current_year, int(e_month), int(e_day))
        except ValueError:
            print("[!] Invalid date(s). Please check the day/month values.")
            continue

        if start_date > end_date:
            print("[!] Start date must be before or equal to end date.")
            continue

        if end_date < date.today():
            print("[!] Date range is in the past. Please enter future dates.")
            continue

        print(f"[+] Selected range: {start_date.strftime('%d %B %Y')} → {end_date.strftime('%d %B %Y')}")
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
            print("[!] Invalid format. Please use MM/YYYY (e.g. 03/2026)")
            continue

        month_str, year_str = raw.split("/")
        month_val = int(month_str)
        year_val = int(year_str)

        if month_val < 1 or month_val > 12:
            print("[!] Month must be between 01 and 12.")
            continue

        # Check it's not entirely in the past
        today = date.today()
        if year_val < today.year or (year_val == today.year and month_val < today.month):
            print("[!] That month is in the past. Please enter a current or future month.")
            continue

        month_name = date(year_val, month_val, 1).strftime("%B %Y")
        print(f"[+] Selected month: {month_name}")
        return {
            "type": "month",
            "dates": None,
            "month": month_val,
            "year": year_val,
        }
