"""Help screens: input formats, function descriptions and shortcut keys."""
from cli.io_utils import ExitProgram, prompt

INPUT_FORMAT_TEXT = """
Input format instructions
-------------------------
Student ID : 3-20 characters, letters and digits only (e.g. 2024001).
Name       : 1-20 characters, letters (English or Chinese), spaces allowed.
Password   : 6-20 characters. Stored as an MD5 hash, never in plain text.
Contact    : Optional, up to 30 characters: phone number or e-mail address.
Book ID    : 1-30 characters: letters, digits, '-', '_' or '.' (ISBN recommended).
Book title : 1-30 characters.   Author: 1-20 characters.
Category   : Optional, up to 10 characters.   Publisher: Optional, up to 30 characters.
Pub. date  : Optional, format YYYY-MM-DD (e.g. 2023-09-01). Invalid dates are rejected.
Stock      : Whole number, 0 or more.
Search     : Title is a partial match; author, category, publisher and book ID are exact.
Import/export files: JSON (list of records) or CSV (header row with the field names).
Tip        : Type 'cancel' at any prompt to abort the current action.
"""

FUNCTION_TEXT = """
Function descriptions
---------------------
Regular users
  Borrow       : Borrow an available copy (limit 5 books at a time, 30-day loan period).
  Return       : Return a book you have on loan; the next reservation is notified.
  Reservation  : Join the queue for a book that is out of stock, or cancel your place.
  Query        : Search books, view book status and your circulation records.

Administrators (in addition to the above)
  User management        : Add, list, view, update, delete users and change roles.
  Book management        : Add, update, delete, search and list books.
  Circulation management : View current loans, overdue items, reservation queues and frequency.
  System statistics      : Totals, low-stock books (fewer than 3 copies), frequency, charts (PNG).
  Data import / export   : Export users (CSV) and books (JSON); import JSON or CSV files.
  Backup and recovery    : Create, list and restore database backups (data/backup).
"""

SHORTCUT_TEXT = """
Shortcut keys
-------------
  Menu numbers or the letter shown in brackets select an option.
  0      : Go back to the previous menu (or log out / exit from the main menu).
  h      : Show help.
  q      : Quit the program immediately.
  cancel : Abort the current input or action at any prompt.
  y / yes: Confirm a critical action (for example deleting a book or user).
"""


def show_help_menu():
    """Display the help topics until the user goes back."""
    while True:
        print()
        print("=== Help ===")
        print("  1. Input format instructions")
        print("  2. Function descriptions")
        print("  3. Shortcut keys")
        print("  0. Back")
        choice = prompt("Select a help topic: ").lower()
        if choice in ("0", "back"):
            return
        if choice in ("q", "quit", "exit"):
            raise ExitProgram()
        if choice == "1":
            print(INPUT_FORMAT_TEXT)
        elif choice == "2":
            print(FUNCTION_TEXT)
        elif choice == "3":
            print(SHORTCUT_TEXT)
        else:
            print("Invalid option.")
