"""Help information: input formats, function descriptions and shortcut keys."""
from ui.console import pause, print_title, read_input

INPUT_FORMATS = """
  Student ID : 1-20 letters or digits, no spaces or symbols (e.g. 2024001).
  Name       : 1-20 characters; Chinese or English letters, spaces, '.', '-'.
  Password   : must not be empty; stored only as an MD5 hash.
  Contact    : optional, up to 30 characters (phone digits or an e-mail address).
  Book ID    : 1-30 letters, digits or hyphens (ISBN recommended, e.g. 978-7-111-12345-6).
  Book title : 1-30 characters; Author: 1-20; Category: 1-10; Publisher: 1-30.
  Dates      : YYYY-MM-DD (e.g. 2024-03-15).
  Stock      : a non-negative whole number.
  Import     : JSON (a list of records, or {"users": [...]} / {"books": [...]})
               or CSV with a header row. Keys such as StudentId/student_id are accepted.
"""

FUNCTION_DESCRIPTIONS = """
  Register   : create a regular user account (student ID, name, password, optional contact).
  Login      : administrators get the administrator menu; other users get the user menu.
  Borrow     : borrow an available book. Limit: 5 books at once, 30-day loan period,
               one copy of the same title at a time.
  Return     : return a borrowed book; the next student in the reservation queue is notified.
  Reserve    : join the queue for a book with no free copies and receive a queue number.
  Search     : fuzzy title search; exact author, category, book ID and publisher search.
               Several conditions can be combined.
  Book status: details, current loans and reservation queue of one book.
  Admin      : user management, book management, circulation management, statistics,
               CSV/JSON import and export, backup and restore, and the system log.
"""

SHORTCUT_KEYS = """
  Numbers    : select a menu item (e.g. 1).
  Letters    : shortcut keys shown in brackets next to a menu item (e.g. 'o' = borrow).
  0 or b     : go back to the previous menu (exit at the main menu, logout in user menus).
  h          : show help from any menu.
  cancel     : type 'cancel' at any input prompt to abort the current operation.
  Ctrl+C     : exit the program at any time.
"""


def show_help():
    while True:
        print_title("HELP INFORMATION")
        print("  1. Input format instructions")
        print("  2. Function descriptions")
        print("  3. Shortcut keys and navigation")
        print("  0. Back")
        choice = read_input("\nSelect a help topic: ").strip().lower()
        if choice in ("0", "b", ""):
            return
        topics = {"1": INPUT_FORMATS, "2": FUNCTION_DESCRIPTIONS, "3": SHORTCUT_KEYS}
        if choice in topics:
            print(topics[choice])
            pause()
        else:
            print("Invalid help topic.")
